from datetime import date, time
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import select, update

from app.agents.planning_graph import guard_activity, propose_activity
from app.core.errors import Problem, forbidden, missing
from app.dependencies.security import DB, Actor
from app.models.care_planning import CarePlan, CareTask, CareTaskEvent
from app.models.entities import AuditLog, Elder, now
from app.repositories.ownership import PageNo, PageSize, audit, elder_access, page_of, scoped
from app.schemas.contracts import Input, Name
from app.services.care_notifications import invalidate_notices
from app.services.care_planning import (
    QUIET_KEY,
    authority_ids,
    current_authority,
    local_now,
    planned_today,
    quiet_now,
    snooze_time,
    task_view,
    today_rows,
)

router = APIRouter(prefix="/elders/{elder_id}/care-planning", tags=["照护计划"])
Kind = Literal["activity", "water", "meal", "rest", "family", "cognitive"]
Revision = Annotated[int, Field(ge=1)]
Hour = Annotated[str, StringConstraints(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")]
TRANSITIONS = {
    "start": {"pending": "in_progress"},
    "complete": {"pending": "completed", "in_progress": "completed"},
    "skip": {"pending": "skipped", "in_progress": "skipped"},
    "fail": {"in_progress": "failed"},
    "retry": {"failed": "pending"},
    "reopen": {"completed": "pending", "skipped": "pending"},
    "snooze": {"pending": "pending", "in_progress": "in_progress"},
}


class Schedule(Input):
    kind: Kind
    start_day: date
    at: Hour
    repeat: Literal["once", "daily", "weekly"]
    reminder: bool = False


class PlanCreate(Schedule):
    request_key: UUID
    title: Name | None = None
    source: Literal["user", "suggestion"]

    @model_validator(mode="after")
    def source_title(self):
        if (self.source == "user") != bool(self.title):
            raise ValueError("仅自定义计划可以提交标题")
        return self


class PlanEdit(Schedule):
    title: Name
    revision: Revision


class PlanAction(Input):
    revision: Revision
    action: Literal["confirm", "pause", "resume", "cancel"]


class TaskAction(Input):
    request_key: UUID
    plan_revision: Revision
    revision: Annotated[int, Field(ge=0)]
    action: Literal["start", "complete", "skip", "fail", "retry", "reopen", "snooze", "share", "unshare"]


class QuietHours(Input):
    start: Hour | None = None
    end: Hour | None = None

    @model_validator(mode="after")
    def window(self):
        if (self.start is None) != (self.end is None) or (self.start is not None and self.start == self.end):
            raise ValueError("免打扰起止时间必须成对且不同")
        return self


def locked_elder(db, user, elder_id):
    elder = elder_access(db, user, elder_id, write=True, self_write=True)
    if db.bind.dialect.name == "sqlite":
        # SQLite ignores FOR UPDATE. Acquire its write transaction before reading task state.
        db.execute(update(Elder).where(Elder.id == elder_id).values(id=Elder.id))
    db.refresh(elder, with_for_update=True)
    if user.id not in authority_ids(db, elder_id):
        raise forbidden()
    return elder


def plan_fields(body):
    return {"kind": body.kind, "start_day": body.start_day, "at": time.fromisoformat(body.at),
            "repeat": body.repeat, "reminder": body.reminder}


def visible_plan(plan, user):
    if user.role != "elder" and plan.source == "elder":
        raise missing()
    return plan


def plan_view(plan):
    fields = ("id", "title", "kind", "source", "status", "start_day", "at", "repeat", "reminder", "revision", "trace")
    result = {key: getattr(plan, key) for key in fields}
    result["source"] = "user" if plan.source == "elder" else plan.source
    return result


def conflict(message="安排已更新，请刷新后再试。"):
    return Problem(409, "care_plan_conflict", message)


@router.get("/plans")
def plans(elder_id: str, db: DB, user: Actor, page: PageNo = 1, size: PageSize = 20):
    elder_access(db, user, elder_id)
    query = select(CarePlan).where(CarePlan.elder_id == elder_id)
    if user.role == "family":
        query = query.where(CarePlan.source != "elder")
    query = query.order_by(CarePlan.created_at.desc(), CarePlan.id)
    return page_of(db, query, page, size, plan_view) | {"can_edit": user.id in set(db.scalars(current_authority(elder_id)))}


@router.post("/plans", status_code=201)
def create_plan(elder_id: str, body: PlanCreate, db: DB, user: Actor):
    locked_elder(db, user, elder_id)
    digest = sha256(body.model_dump_json().encode()).hexdigest()
    existing = db.scalar(select(CarePlan).where(CarePlan.elder_id == elder_id,
        CarePlan.creator_id == user.id, CarePlan.request_key == str(body.request_key)))
    if existing:
        if existing.request_digest != digest:
            raise conflict("这次提交编号已用于另一份安排。")
        return plan_view(existing)
    if body.start_day < local_now().date():
        raise Problem(422, "care_plan_date", "开始日期不能早于今天。")
    suggested = body.source == "suggestion"
    if suggested:
        if user.role != "family":
            raise forbidden("请由家属发起日常建议。")
        result = propose_activity(body.kind)
        title, trace = result["title"], result["trace"]
    else:
        title = body.title
        guard_activity(title)
        trace = [{"agent": "user", "action": "configured"}]
    plan = CarePlan(elder_id=elder_id, creator_id=user.id, authorized_by=None if suggested else user.id,
        request_key=str(body.request_key), request_digest=digest, title=title,
        source="elder" if user.role == "elder" else body.source,
        status="awaiting_confirmation" if suggested else "active", trace=trace, **plan_fields(body))
    db.add(plan)
    db.flush()
    audit(db, user, elder_id, "care_plan.create", plan.id)
    db.commit()
    return plan_view(plan)


@router.patch("/plans/{plan_id}")
def edit_plan(elder_id: str, plan_id: str, body: PlanEdit, db: DB, user: Actor):
    locked_elder(db, user, elder_id)
    plan = visible_plan(scoped(db, CarePlan, elder_id, plan_id), user)
    if plan.revision != body.revision or plan.status == "cancelled":
        raise conflict()
    if body.start_day != plan.start_day and body.start_day < local_now().date():
        raise Problem(422, "care_plan_date", "开始日期不能改到过去。")
    if plan.source == "suggestion" and (body.title != plan.title or body.kind != plan.kind):
        raise conflict("建议的活动内容固定。您可以取消后新建设定。")
    guard_activity(body.title)
    for name, value in {"title": body.title, **plan_fields(body)}.items():
        setattr(plan, name, value)
    if plan.source == "suggestion":
        plan.status, plan.authorized_by = "awaiting_confirmation", None
    elif plan.status == "active":
        plan.authorized_by = user.id
    plan.revision += 1
    invalidate_notices(db, plan.id, revision=plan.revision if plan.status == "active" and plan.reminder else None)
    audit(db, user, elder_id, "care_plan.edit", plan.id)
    db.commit()
    return plan_view(plan)


@router.post("/plans/{plan_id}/transition")
def transition(elder_id: str, plan_id: str, body: PlanAction, db: DB, user: Actor):
    locked_elder(db, user, elder_id)
    plan = visible_plan(scoped(db, CarePlan, elder_id, plan_id), user)
    rules = {"confirm": ({"awaiting_confirmation"}, "active"), "pause": ({"active"}, "paused"),
             "resume": ({"paused"}, "active"), "cancel": ({"active", "paused", "awaiting_confirmation"}, "cancelled")}
    allowed, target = rules[body.action]
    if plan.revision != body.revision or plan.status not in allowed:
        raise conflict()
    if target == "active":
        if plan.repeat == "once" and plan.start_day < local_now().date():
            raise conflict("这项一次性安排已过期，请修改日期。")
        guard_activity(plan.title)
    plan.status, plan.authorized_by = target, user.id if target == "active" else None
    plan.revision += 1
    if target != "active":
        invalidate_notices(db, plan.id)
    audit(db, user, elder_id, "care_plan." + body.action, plan.id)
    db.commit()
    return plan_view(plan)


@router.get("/today")
def today(elder_id: str, db: DB, user: Actor):
    elder = elder_access(db, user, elder_id, serialize=True)
    instant = local_now()
    items = today_rows(db, elder, instant, shared_only=user.role == "family")
    suggestions = []
    if user.role == "elder":
        suggestions = [plan_view(plan) for plan in db.scalars(select(CarePlan).where(
            CarePlan.elder_id == elder_id, CarePlan.source == "suggestion", CarePlan.status == "awaiting_confirmation",
            (CarePlan.start_day >= instant.date()) | (CarePlan.repeat != "once"),
        ).order_by(CarePlan.start_day, CarePlan.at, CarePlan.id).limit(20))]
    return {"day": instant.date(), "items": items, "suggestions": suggestions}


@router.get("/quiet-hours")
def get_quiet_hours(elder_id: str, db: DB, user: Actor):
    return elder_access(db, user, elder_id).settings.get(QUIET_KEY) or {"start": None, "end": None}


@router.put("/quiet-hours")
def set_quiet_hours(elder_id: str, body: QuietHours, db: DB, user: Actor):
    elder = locked_elder(db, user, elder_id)
    value = body.model_dump()
    elder.settings = {**elder.settings, QUIET_KEY: value if body.start else None}
    audit(db, user, elder_id, "care_plan.quiet_hours")
    db.commit()
    return value


@router.post("/plans/{plan_id}/days/{day}")
def task_action(elder_id: str, plan_id: str, day: date, body: TaskAction, db: DB, user: Actor):
    if user.role != "elder":
        raise forbidden("执行记录由老人本人确认和分享。")
    elder = locked_elder(db, user, elder_id)
    plan = scoped(db, CarePlan, elder_id, plan_id)
    instant = local_now()
    task = db.get(CareTask, (plan.id, day), with_for_update=True)
    authorized = plan.authorized_by in authority_ids(db, elder_id)
    quiet = quiet_now(elder.settings.get(QUIET_KEY), instant)
    existing = db.scalar(select(CareTaskEvent).where(CareTaskEvent.plan_id == plan_id,
        CareTaskEvent.day == day, CareTaskEvent.request_key == str(body.request_key)))
    if existing and existing.action != body.action:
        raise conflict("这次提交编号已用于另一项操作。")
    if existing:
        return task_view(plan, task, instant, quiet, authorized, day=day)
    task = change_task(db, user, elder_id, plan, task, day, instant, quiet, authorized, body)
    reply = task_view(plan, task, instant, quiet, authorized, day=day)
    db.commit()
    return reply


def change_task(db, user, elder_id, plan, task, day, instant, quiet, authorized, body):
    if plan.revision != body.plan_revision or (task.revision if task else 0) != body.revision:
        raise conflict()
    if body.action in {"share", "unshare"}:
        if not task or task.status != "completed":
            raise conflict("只有您明确完成的安排可以分享。")
        task.shared = body.action == "share"
    else:
        if day != instant.date() or not authorized or plan.status != "active" or not planned_today(plan, day):
            raise conflict("这项安排目前不可执行。")
        state = task.status if task else "pending"
        next_state = TRANSITIONS[body.action].get(state)
        if not next_state:
            raise conflict("当前状态不能执行此操作。")
        if body.action == "snooze" and (not task_view(plan, task, instant, quiet, authorized)["due"]
                or instant.time() >= time(23, 45)):
            raise conflict("这项提醒现在不能延后，可稍后回来查看。")
        if task is None:
            task = CareTask(plan_id=plan.id, day=day, title=plan.title, revision=0)
            db.add(task)
        task.title = plan.title
        task.status = next_state
        if next_state != "completed":
            task.shared = False
        if body.action == "snooze":
            task.snooze_until = snooze_time(instant)
        elif next_state not in {"pending", "in_progress"}:
            task.snooze_until = None
        if body.action == "snooze" or next_state not in {"pending", "in_progress"}:
            invalidate_notices(db, plan.id)
    task.revision += 1
    db.add(CareTaskEvent(plan_id=plan.id, day=day, action=body.action, request_key=str(body.request_key), created_at=now()))
    audit(db, user, elder_id, "care_task." + body.action, plan.id)
    return task


@router.get("/history")
def history(elder_id: str, db: DB, user: Actor, page: PageNo = 1, size: PageSize = 20):
    elder_access(db, user, elder_id, serialize=True)
    query = select(CareTask, CarePlan.revision).join(CarePlan).where(CarePlan.elder_id == elder_id)
    if user.role == "family":
        query = query.where(CareTask.shared.is_(True), CareTask.status == "completed")
    return page_of(db, query.order_by(CareTask.day.desc(), CareTask.updated_at.desc(), CareTask.plan_id), page, size,
        lambda row: {"plan_id": row[0].plan_id, "title": row[0].title, "day": row[0].day, "status": row[0].status,
                     "updated_at": row[0].updated_at, "shared": row[0].shared, "revision": row[0].revision,
                     "plan_revision": row[1]}, rows=True)


@router.get("/plans/{plan_id}/changes")
def changes(elder_id: str, plan_id: str, db: DB, user: Actor, page: PageNo = 1, size: PageSize = 20):
    elder_access(db, user, elder_id)
    visible_plan(scoped(db, CarePlan, elder_id, plan_id), user)
    query = select(AuditLog).where(AuditLog.elder_id == elder_id, AuditLog.resource_id == plan_id,
                                  AuditLog.action.startswith("care_plan.")).order_by(AuditLog.created_at.desc(), AuditLog.id)
    return page_of(db, query, page, size, lambda row: {"action": row.action, "at": row.created_at})
