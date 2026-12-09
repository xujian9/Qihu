import json
from datetime import UTC, datetime, time, timedelta

import httpx
from sqlalchemy import and_, exists, func, or_, select, update

from app.models.care_notifications import CareNotice, CarePushDevice
from app.models.care_planning import CarePlan, CareTask
from app.models.entities import Elder
from app.services.care_planning import QUIET_KEY, authority_ids, local_now, planned_today, quiet_now

WAITING = ("pending", "in_progress")


def lock_elder(db, elder_id):
    if db.bind.dialect.name == "sqlite":
        db.execute(update(Elder).where(Elder.id == elder_id).values(id=Elder.id))
    return db.get(Elder, elder_id, with_for_update=True)


def utc_naive(instant):
    return instant.astimezone(UTC).replace(tzinfo=None)


def schedule(plan, task, instant):
    if task and task.snooze_until:
        return task.snooze_until.isoformat(), task.snooze_until
    return "initial", utc_naive(datetime.combine(instant.date(), plan.at, instant.tzinfo))


def expire_or_cancel(plan, task, elder, notice, instant, authorities):
    if notice.day != instant.date():
        return "expired", "day_ended"
    if (plan.status != "active" or not plan.reminder or not planned_today(plan, notice.day)
            or plan.authorized_by not in authorities or (task and task.status not in WAITING)
            or not elder):
        return "cancelled", None
    slot, _ = schedule(plan, task, instant)
    if slot != notice.slot or notice.plan_revision != plan.revision:
        return "cancelled", None
    return None


def pending_occurrences(db, instant):
    day = instant.date()
    current = utc_naive(instant)
    delivered = exists(select(CareNotice.id).where(CareNotice.plan_id == CarePlan.id, CareNotice.day == day,
        or_(CareNotice.status != "cancelled", CareNotice.attempts != 0),
        or_(and_(CareTask.snooze_until.is_(None), CareNotice.slot == "initial"),
            and_(CareTask.snooze_until.is_not(None), CareNotice.due_at == CareTask.snooze_until))))
    weekday = (func.weekday(CarePlan.start_day) == day.weekday() if db.bind.dialect.name == "mysql"
               else func.strftime("%w", CarePlan.start_day) == str((day.weekday() + 1) % 7))
    return select(CarePlan.elder_id, CarePlan.id).outerjoin(CareTask, and_(CareTask.plan_id == CarePlan.id,
        CareTask.day == day)).where(CarePlan.status == "active", CarePlan.reminder.is_(True),
            CarePlan.start_day <= day, CarePlan.at <= instant.time(),
            or_(CarePlan.start_day == day, CarePlan.repeat == "daily", and_(CarePlan.repeat == "weekly", weekday)),
            or_(CareTask.plan_id.is_(None), CareTask.status.in_(WAITING)),
            or_(CareTask.snooze_until.is_(None), CareTask.snooze_until <= current), ~delivered
        ).order_by(CarePlan.at, CarePlan.id)


def fill_notices(sessions, instant):
    day = instant.date()
    with sessions() as db:
        candidates = list(db.execute(pending_occurrences(db, instant).limit(50)))
    for elder_id, plan_id in candidates:
        with sessions() as db, db.begin():
            elder = lock_elder(db, elder_id)
            plan = db.get(CarePlan, plan_id)
            if (not elder or not plan or not plan.reminder or plan.status != "active" or not planned_today(plan, day)
                    or plan.authorized_by not in authority_ids(db, elder_id)):
                continue
            task = db.get(CareTask, (plan_id, day))
            slot, due_at = schedule(plan, task, instant)
            if (task and task.status not in WAITING) or due_at > utc_naive(instant):
                continue
            previous = db.scalar(select(CareNotice).where(CareNotice.plan_id == plan_id,
                                 CareNotice.day == day, CareNotice.slot == slot))
            if previous:
                if previous.status == "cancelled" and not previous.attempts:
                    previous.status, previous.reason, previous.plan_revision = "queued", None, plan.revision
                    previous.due_at, previous.next_attempt = due_at, utc_naive(instant)
            else:
                db.add(CareNotice(plan_id=plan_id, day=day, slot=slot, plan_revision=plan.revision,
                                  status="queued", due_at=due_at, next_attempt=utc_naive(instant)))


def claim(sessions, elder_id, notice_id, instant, provider):
    with sessions() as db, db.begin():
        elder = lock_elder(db, elder_id)
        row = db.get(CareNotice, notice_id)
        current = utc_naive(instant)
        if not row or row.status != "queued" or row.next_attempt > current:
            return None
        plan = db.get(CarePlan, row.plan_id)
        task = db.get(CareTask, (plan.id, row.day))
        if terminal := expire_or_cancel(plan, task, elder, row, instant, authority_ids(db, elder_id)):
            row.status, row.reason = terminal
            return None
        _, due_at = schedule(plan, task, instant)
        if due_at > current:
            row.due_at = row.next_attempt = due_at
            return None
        if quiet_now(elder.settings.get(QUIET_KEY), instant):
            end = time.fromisoformat(elder.settings[QUIET_KEY]["end"])
            boundary = datetime.combine(instant.date(), end, instant.tzinfo)
            # Recheck each cycle so editing quiet hours takes effect without waiting for the old boundary.
            row.next_attempt = min(utc_naive(boundary if boundary > instant else boundary + timedelta(days=1)),
                                   current + timedelta(seconds=30))
            return None
        device = db.get(CarePushDevice, elder_id)
        if not provider or not device or device.owner_id not in authority_ids(db, elder_id):
            row.status, row.reason = "in_site", "push_unavailable" if not provider else "notification_disabled"
            return None
        row.generation, row.claimed_at = device.generation, current
        row.status = "sending"
        row.attempts += 1
        return device, row.attempts


def deliver(sessions, elder_id, notice_id, instant, provider):
    claimed = claim(sessions, elder_id, notice_id, instant, provider)
    if not claimed:
        return
    device, attempt = claimed
    # The worker retrieves authorization again before showing any queued push.
    try:
        code = provider.send(device, json.dumps({"notice": notice_id, "generation": device.generation}).encode(),
                             notice_id.replace("-", ""))
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ProxyError):
        code = -1
    except httpx.RequestError:
        code = None
    except (ValueError, OSError):
        code = 400
    with sessions() as db, db.begin():
        lock_elder(db, elder_id)
        row = db.get(CareNotice, notice_id)
        if not row or row.status != "sending":
            return
        if code in (201, 202, 204):
            row.status, row.reason = "submitted", None
        elif code in (404, 410):
            row.status, row.reason = "failed", "subscription_expired"
            current = db.get(CarePushDevice, elder_id)
            if current and current.generation == device.generation:
                db.delete(current)
        elif code is not None and (code in (-1, 429) or code >= 500) and attempt < 3:
            row.status, row.reason = "queued", "push_connection_retry" if code == -1 else "provider_retry"
            row.next_attempt = utc_naive(instant) + timedelta(minutes=2 ** (attempt - 1))
        else:
            row.status = "failed"
            row.reason = ("delivery_unknown" if code is None else "push_connection_failed" if code == -1
                          else "provider_rejected")


def run_notice_cycle(sessions, provider=None, *, instant=None):
    clock = (lambda: instant) if instant else local_now
    instant = clock()
    current = utc_naive(instant)
    fill_notices(sessions, instant)
    with sessions() as db, db.begin():
        db.execute(update(CareNotice).where(CareNotice.status.in_(("sending", "displaying", "submitted")),
            CareNotice.claimed_at < current - timedelta(minutes=2)).values(status="failed", reason="delivery_unknown"))
        db.execute(update(CareNotice).where(CareNotice.status == "queued", CareNotice.day < instant.date())
                   .values(status="expired", reason="day_ended"))
        ready = list(db.execute(select(CarePlan.elder_id, CareNotice.id).join(CarePlan).where(
            CareNotice.status == "queued", CareNotice.next_attempt <= current,
        ).order_by(CareNotice.next_attempt, CareNotice.id).limit(30)))
    for elder_id, notice_id in ready:
        deliver(sessions, elder_id, notice_id, clock(), provider)


def invalidate_notices(db, plan_id, *, revision=None):
    conditions = (CareNotice.plan_id == plan_id, CareNotice.status.in_(("queued", "sending", "submitted", "displaying")))
    if revision is not None:
        db.execute(update(CareNotice).where(*conditions, CareNotice.status == "queued")
                   .values(plan_revision=revision))
        conditions += (CareNotice.status != "queued",)
    db.execute(update(CareNotice).where(*conditions).values(status="cancelled"))
