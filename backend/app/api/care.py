from datetime import date
from typing import Literal

from fastapi import APIRouter
from sqlalchemy import select

from app.core.errors import forbidden, missing
from app.dependencies.security import DB, Actor
from app.models.entities import Alert, CareEvent, Reminder, ReminderRecord, now
from app.repositories.ownership import PageNo, PageSize, audit, elder_access, page_of, scoped
from app.schemas.contracts import (
    Acknowledge,
    AlertRead,
    Completion,
    EventRead,
    EventWrite,
    Kind,
    Page,
    ReminderPatch,
    ReminderRead,
    ReminderWrite,
    Severity,
)
from app.services.clock import local_day

router = APIRouter(prefix="/elders/{elder_id}", tags=["提醒与照护事件"])


def reminders_with_completion(elder_id: str, day: date):
    return (
        select(Reminder, ReminderRecord.status)
        .outerjoin(
            ReminderRecord,
            (ReminderRecord.reminder_id == Reminder.id) & (ReminderRecord.scheduled_date == day),
        )
        .where(Reminder.elder_id == elder_id)
        .order_by(Reminder.scheduled_time, Reminder.id)
    )


def reminder_result(reminder, status):
    return ReminderRead.model_validate(reminder).model_copy(update={"done": status == "done"})


@router.get("/reminders", response_model=Page[ReminderRead])
def reminders(
    elder_id: str,
    db: DB,
    user: Actor,
    page: PageNo = 1,
    size: PageSize = 20,
    kind: Kind | None = None,
    enabled: bool | None = None,
    day: date | None = None,
):
    elder_access(db, user, elder_id)
    query = reminders_with_completion(elder_id, day or local_day())
    if kind:
        query = query.where(Reminder.kind == kind)
    if user.role == "elder" or enabled is not None:
        query = query.where(Reminder.enabled == (True if user.role == "elder" else enabled))
    return page_of(db, query, page, size, lambda row: reminder_result(*row), rows=True)


@router.post("/reminders", status_code=201, response_model=ReminderRead)
def reminder_add(elder_id: str, body: ReminderWrite, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    reminder = Reminder(elder_id=elder_id, creator_id=user.id, **body.model_dump())
    db.add(reminder)
    db.flush()
    audit(db, user, elder_id, "reminder.create", reminder.id)
    db.commit()
    return reminder


@router.get("/reminders/{reminder_id}", response_model=ReminderRead)
def reminder_get(elder_id: str, reminder_id: str, db: DB, user: Actor):
    elder_access(db, user, elder_id)
    query = reminders_with_completion(elder_id, local_day()).where(Reminder.id == reminder_id)
    if user.role == "elder":
        query = query.where(Reminder.enabled.is_(True))
    row = db.execute(query).first()
    if row is None:
        raise missing()
    return reminder_result(*row)


@router.patch("/reminders/{reminder_id}", response_model=ReminderRead)
def reminder_edit(elder_id: str, reminder_id: str, body: ReminderPatch, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    item = scoped(db, Reminder, elder_id, reminder_id)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(item, key, value)
    audit(db, user, elder_id, "reminder.edit", reminder_id)
    db.commit()
    return reminder_get(elder_id, reminder_id, db, user)


@router.delete("/reminders/{reminder_id}", status_code=204)
def reminder_delete(elder_id: str, reminder_id: str, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    db.delete(scoped(db, Reminder, elder_id, reminder_id))
    audit(db, user, elder_id, "reminder.delete", reminder_id)
    db.commit()


@router.put("/reminders/{reminder_id}/completion", response_model=ReminderRead)
def completion(elder_id: str, reminder_id: str, body: Completion, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, self_write=True)
    reminder = scoped(db, Reminder, elder_id, reminder_id)
    if not reminder.enabled:
        raise missing()
    day = local_day()
    record = db.scalar(
        select(ReminderRecord).where(ReminderRecord.reminder_id == reminder_id, ReminderRecord.scheduled_date == day)
    )
    status = "done" if body.done else "open"
    if record is None:
        record = ReminderRecord(reminder_id=reminder_id, scheduled_date=day, status="open")
        db.add(record)
    if record.status != status:
        record.status = status
        record.actor_id = user.id
        record.acknowledged_at = now() if body.done else None
        audit(db, user, elder_id, "reminder.complete" if body.done else "reminder.reopen", reminder_id)
    db.commit()
    return reminder_result(reminder, status)


@router.get("/care-events", response_model=Page[EventRead])
def events(elder_id: str, db: DB, user: Actor, page: PageNo = 1, size: PageSize = 20, severity: Severity | None = None):
    elder_access(db, user, elder_id)
    if user.role != "family":
        raise forbidden()
    query = select(CareEvent).where(CareEvent.elder_id == elder_id).order_by(CareEvent.created_at.desc(), CareEvent.id)
    if severity:
        query = query.where(CareEvent.severity == severity)
    return page_of(db, query, page, size, EventRead.model_validate)


@router.post("/care-events", status_code=201, response_model=EventRead)
def create_event(elder_id: str, body: EventWrite, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    event = CareEvent(elder_id=elder_id, actor_id=user.id, **body.model_dump())
    db.add(event)
    db.flush()
    if event.severity in {"关注", "优先"}:
        db.add(Alert(care_event_id=event.id))
    audit(db, user, elder_id, "care_event.create", event.id)
    db.commit()
    return event


def alert_result(row):
    alert, event = row
    return AlertRead(
        id=alert.id,
        status=alert.status,
        resolution=alert.resolution,
        acknowledged_at=alert.acknowledged_at,
        event=EventRead.model_validate(event),
    )


def elder_alerts(elder_id: str):
    return (
        select(Alert, CareEvent)
        .join(CareEvent, Alert.care_event_id == CareEvent.id)
        .where(CareEvent.elder_id == elder_id)
        .order_by(Alert.created_at.desc(), Alert.id)
    )


@router.get("/alerts", response_model=Page[AlertRead])
def alerts(
    elder_id: str,
    db: DB,
    user: Actor,
    page: PageNo = 1,
    size: PageSize = 20,
    status: Literal["pending", "acknowledged"] | None = None,
):
    elder_access(db, user, elder_id)
    if user.role != "family":
        raise forbidden()
    query = elder_alerts(elder_id)
    if status:
        query = query.where(Alert.status == status)
    return page_of(db, query, page, size, alert_result, rows=True)


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertRead)
def acknowledge(elder_id: str, alert_id: str, body: Acknowledge, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    row = db.execute(elder_alerts(elder_id).where(Alert.id == alert_id)).first()
    if row is None:
        raise missing()
    alert = row[0]
    if alert.status == "pending":
        alert.status = "acknowledged"
        alert.acknowledged_at = now()
        alert.acknowledged_by = user.id
        alert.resolution = body.resolution
        audit(db, user, elder_id, "alert.acknowledge", alert_id)
        db.commit()
    return alert_result(row)
