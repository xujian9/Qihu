from binascii import Error as Base64Error
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Request
from pydantic import Field
from sqlalchemy import select

from app.api.care_planning import locked_elder, visible_plan
from app.core.errors import Problem, forbidden
from app.dependencies.security import DB, Actor
from app.models.care_notifications import CareNotice, CarePushDevice
from app.models.care_planning import CarePlan, CareTask
from app.repositories.ownership import audit, elder_access, scoped
from app.schemas.contracts import Input
from app.services.care_notifications import expire_or_cancel, lock_elder, utc_naive
from app.services.care_planning import QUIET_KEY, authority_ids, local_now, quiet_now
from app.services.web_push import push_origin, validate_keys

router = APIRouter(tags=["照护提醒"])
BASE = "/elders/{elder_id}/care-planning"


class Subscription(Input):
    endpoint: Annotated[str, Field(max_length=2048)]
    p256dh: Annotated[str, Field(max_length=88)]
    auth: Annotated[str, Field(max_length=24)]


class Receipt(Input):
    notice: UUID
    generation: UUID
    displayed: bool | None = None


def elder_only(user):
    if user.role != "elder":
        raise forbidden("浏览器提醒由老人本人启用或关闭。")


@router.get(BASE + "/push/{device_id}")
def subscription(elder_id: str, device_id: UUID, request: Request, db: DB, user: Actor):
    elder_only(user)
    elder_access(db, user, elder_id)
    provider = request.app.state.care_push
    device = db.get(CarePushDevice, elder_id)
    return {"public_key": provider.public_key if provider else None,
            "enabled": bool(device and device.owner_id == user.id and device.device_id == str(device_id)),
            "other_device": bool(device and device.owner_id == user.id and device.device_id != str(device_id))}


@router.put(BASE + "/push/{device_id}", status_code=204)
def enable(elder_id: str, device_id: UUID, body: Subscription, request: Request, db: DB, user: Actor):
    elder_only(user)
    if not request.app.state.care_push:
        raise Problem(503, "push_unavailable", "系统通知暂不可用，您仍可查看站内提醒。")
    try:
        push_origin(body.endpoint)
        validate_keys(body.p256dh, body.auth)
    except (ValueError, Base64Error) as exc:
        raise Problem(422, "push_subscription_invalid", "浏览器订阅无效或暂不受支持。") from exc
    locked_elder(db, user, elder_id)
    device = db.get(CarePushDevice, elder_id)
    values = {"owner_id": user.id, "device_id": str(device_id), **body.model_dump()}
    if device and all(getattr(device, key) == value for key, value in values.items()):
        return
    if not device:
        device = CarePushDevice(elder_id=elder_id)
        db.add(device)
    for key, value in values.items():
        setattr(device, key, value)
    device.generation = str(uuid4())
    audit(db, user, elder_id, "care_push.enabled")
    db.commit()


@router.delete(BASE + "/push/{device_id}", status_code=204)
def disable(elder_id: str, device_id: UUID, db: DB, user: Actor):
    elder_only(user)
    locked_elder(db, user, elder_id)
    device = db.get(CarePushDevice, elder_id)
    if device and device.owner_id == user.id and device.device_id == str(device_id):
        db.delete(device)
        audit(db, user, elder_id, "care_push.disabled")
        db.commit()


@router.post("/care-reminder-display")
def display(body: Receipt, db: DB):
    notice_id, generation = str(body.notice), str(body.generation)
    elder_id = db.scalar(select(CarePlan.elder_id).join(CareNotice).where(
        CareNotice.id == notice_id, CareNotice.generation == generation))
    if not elder_id:
        return {"display": False}
    elder = lock_elder(db, elder_id)
    device = db.get(CarePushDevice, elder_id)
    row = db.get(CareNotice, notice_id)
    if not device or device.generation != generation or not row or row.generation != generation:
        return {"display": False}
    instant = local_now()
    plan = db.get(CarePlan, row.plan_id)
    task = db.get(CareTask, (plan.id, row.day))
    authorities = authority_ids(db, elder_id)
    if (row.status not in ("sending", "submitted", "displaying") or not row.claimed_at
            or (utc_naive(instant) - row.claimed_at).total_seconds() > 90 or device.owner_id not in authorities
            or expire_or_cancel(plan, task, elder, row, instant, authorities)
            or quiet_now(elder.settings.get(QUIET_KEY), instant)):
        return {"display": False}
    if body.displayed is not None:
        if row.status == "displaying":
            row.status, row.reason = ("displayed", None) if body.displayed else ("failed", "browser_display_failed")
            db.commit()
        return {"display": False}
    if row.status == "displaying":
        return {"display": False}
    row.status = "displaying"
    db.commit()
    return {"display": True}


@router.get(BASE + "/plans/{plan_id}/delivery")
def delivery(elder_id: str, plan_id: str, db: DB, user: Actor):
    elder_access(db, user, elder_id)
    plan = visible_plan(scoped(db, CarePlan, elder_id, plan_id), user)
    # Notifications are operational metadata. Task outcomes remain in the separately authorized history endpoint.
    query = select(CareNotice).where(CareNotice.plan_id == plan.id, CareNotice.status != "cancelled")
    if user.role == "family":
        query = query.where(CareNotice.slot == "initial")
    last = db.scalar(query
                     .order_by(CareNotice.day.desc(), CareNotice.due_at.desc()).limit(1))
    return {"state": last.status, "reason": last.reason, "at": last.due_at.isoformat() + "Z"} if last else None
