from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.models.care_notifications import CareNotice
from app.models.care_planning import CarePlan, CareTask
from app.models.entities import AuditLog, FamilyRelation, User
from app.services.clock import CARE_TZ

ACTIVITIES = {
    "activity": "选一件您喜欢、做起来舒适的日常活动",
    "water": "在方便的时候喝点水",
    "meal": "给今天的用餐留一点时间",
    "rest": "安排一小段安静休息时间",
    "family": "如果您愿意，和家人聊几句",
    "cognitive": "看看熟悉的照片，说说您记得的一件事",
}
QUIET_KEY = "care_plan_quiet_hours"


def local_now():
    return datetime.now(CARE_TZ)


def current_authority(elder_id):
    return select(FamilyRelation.user_id).join(User, User.id == FamilyRelation.user_id).where(
        FamilyRelation.elder_id == elder_id, FamilyRelation.revoked_at.is_(None), User.enabled.is_(True),
        ((User.role == "elder") & (FamilyRelation.permission == "self"))
        | ((User.role == "family") & FamilyRelation.permission.in_(("owner", "manager"))),
    )


def authority_ids(db, elder_id):
    return set(db.scalars(current_authority(elder_id).with_for_update(read=True)))


def invalidate_authority(db, elder_id, actor_id, revoked_by):
    if not actor_id:
        return
    for plan in db.scalars(select(CarePlan).where(
        CarePlan.elder_id == elder_id, CarePlan.authorized_by == actor_id, CarePlan.status == "active",
    ).with_for_update()):
        plan.status, plan.authorized_by = "paused", None
        plan.revision += 1
        db.execute(update(CareNotice).where(CareNotice.plan_id == plan.id,
            CareNotice.status.in_(("queued", "sending", "submitted", "displaying"))).values(status="cancelled"))
        db.add(AuditLog(actor_id=revoked_by, elder_id=elder_id, resource_id=plan.id,
                        action="care_plan.authorization_revoked"))


def planned_today(plan, day):
    return day >= plan.start_day and (
        plan.repeat == "daily" or day == plan.start_day or (plan.repeat == "weekly" and day.weekday() == plan.start_day.weekday())
    )


def quiet_now(window, instant):
    if not window:
        return False
    current = instant.strftime("%H:%M")
    start, end = window['start'], window['end']
    return start <= current < end if start < end else current >= start or current < end


def today_rows(db, elder, instant, *, shared_only=False):
    day = instant.date()
    if shared_only:
        rows = db.execute(select(CarePlan, CareTask).join(CareTask).where(
            CarePlan.elder_id == elder.id, CareTask.day == day, CareTask.shared.is_(True),
        ).order_by(CarePlan.at, CarePlan.id))
    else:
        rows = db.execute(select(CarePlan, CareTask).outerjoin(
            CareTask, (CareTask.plan_id == CarePlan.id) & (CareTask.day == day),
        ).where(CarePlan.elder_id == elder.id, (CarePlan.status == "active") | CareTask.plan_id.is_not(None))
          .order_by(CarePlan.at, CarePlan.id))
    authorized = set(db.scalars(current_authority(elder.id)))
    quiet = quiet_now(elder.settings.get(QUIET_KEY), instant)
    return [task_view(plan, task, instant, quiet, plan.authorized_by in authorized)
            for plan, task in rows if task or (plan.authorized_by in authorized and planned_today(plan, day))]


def task_view(plan, task, instant, quiet, authorized, *, day=None):
    day = day or instant.date()
    active = day == instant.date() and authorized and plan.status == "active" and planned_today(plan, day)
    status = task.status if task else "pending"
    if not active and status in {"pending", "in_progress"}:
        status = "cancelled" if plan.status == "cancelled" else "paused"
    snooze = task.snooze_until.replace(tzinfo=UTC).astimezone(CARE_TZ) if task and task.snooze_until else None
    due = (active and plan.reminder and status in {"pending", "in_progress"} and not quiet
           and plan.at <= instant.time() and (not snooze or instant >= snooze))
    title = task.title if task and task.status in {"completed", "skipped", "failed"} else plan.title
    return {"plan_id": plan.id, "title": title, "day": day, "kind": plan.kind,
            "at": plan.at, "status": status, "plan_revision": plan.revision, "revision": task.revision if task else 0,
            "shared": bool(task and task.shared), "due": due, "active": active, "reminder": plan.reminder and active,
            "snooze_until": snooze}


def snooze_time(instant):
    # Use the precision shared by the MySQL and SQLite schedule schemas.
    return (instant + timedelta(minutes=15)).astimezone(UTC).replace(tzinfo=None, microsecond=0)
