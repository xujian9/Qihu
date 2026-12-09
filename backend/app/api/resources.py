from fastapi import APIRouter
from sqlalchemy import select

from app.core.errors import Problem, forbidden, missing
from app.dependencies.security import DB, Actor
from app.models.entities import Device, FamilyRelation, VoiceConsent, now
from app.repositories.ownership import PageNo, PageSize, audit, elder_access, page_of, scoped
from app.schemas.contracts import ConsentRead, ConsentRequest, DeviceRead, DeviceWrite, Page
from app.services.clock import local_day
from app.services.memory_revision import invalidate_memory_view

router = APIRouter(prefix="/elders/{elder_id}", tags=["语音授权与设备"])


def consent_record(item: VoiceConsent) -> ConsentRead:
    status = "expired" if item.status in {"pending", "granted"} and item.expires_on < local_day() else item.status
    return ConsentRead(
        id=item.id,
        speaker=item.speaker,
        scope=item.purpose,
        expires=item.expires_on,
        speaker_id=item.speaker_id,
        status=status,
    )


@router.get("/voice-consents", response_model=Page[ConsentRead])
def voice_consents(elder_id: str, db: DB, user: Actor, page: PageNo = 1, size: PageSize = 20):
    elder_access(db, user, elder_id)
    if user.role != "family":
        raise forbidden()
    query = (
        select(VoiceConsent)
        .where(VoiceConsent.elder_id == elder_id)
        .order_by(VoiceConsent.created_at.desc(), VoiceConsent.id)
    )
    return page_of(db, query, page, size, consent_record)


@router.post("/voice-consents", status_code=201, response_model=ConsentRead)
def request_voice(elder_id: str, body: ConsentRequest, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    if body.expires < local_day():
        raise Problem(422, "consent_date", "授权到期时间不能早于今天。")
    speaker_id = body.speaker_id
    if body.relation_id:
        relation = scoped(db, FamilyRelation, elder_id, body.relation_id)
        if not relation.user_id or (speaker_id and speaker_id != relation.user_id):
            raise missing("没有找到可关联的声音本人账号。")
        speaker_id = relation.user_id
    if speaker_id and not db.scalar(
        select(FamilyRelation.id).where(
            FamilyRelation.elder_id == elder_id,
            FamilyRelation.user_id == speaker_id,
            FamilyRelation.revoked_at.is_(None),
            FamilyRelation.permission.in_(["owner", "viewer", "manager"]),
        )
    ):
        raise missing("没有找到可关联的声音本人账号。")
    item = VoiceConsent(
        elder_id=elder_id,
        speaker=body.speaker,
        purpose=body.scope,
        speaker_id=speaker_id,
        requested_by=user.id,
        expires_on=body.expires,
    )
    db.add(item)
    db.flush()
    audit(db, user, elder_id, "voice.request", item.id)
    db.commit()
    return consent_record(item)


@router.post("/voice-consents/{consent_id}/revoke", response_model=ConsentRead)
def revoke(elder_id: str, consent_id: str, db: DB, user: Actor):
    elder = elder_access(db, user, elder_id, serialize=True)
    item = scoped(db, VoiceConsent, elder_id, consent_id)
    if not item.speaker_id or item.speaker_id != user.id:
        elder_access(db, user, elder_id, write=True)
    item = db.get(VoiceConsent, consent_id, with_for_update=True, populate_existing=True)
    if item is None:
        raise missing()
    if not item.revoked_at:
        item.status = "revoked"
        item.revoked_at = now()
        remove_voice_binding(elder, item.id)
        audit(db, user, elder_id, "voice.revoke", item.id)
        invalidate_memory_view(db, elder_id)
        db.commit()
    return consent_record(item)


@router.delete("/voice-consents/{consent_id}", status_code=204)
def remove_consent(elder_id: str, consent_id: str, db: DB, user: Actor):
    elder = elder_access(db, user, elder_id, write=True)
    remove_voice_binding(elder, consent_id)
    db.delete(scoped(db, VoiceConsent, elder_id, consent_id))
    audit(db, user, elder_id, "voice.delete", consent_id)
    invalidate_memory_view(db, elder_id)
    db.commit()


def remove_voice_binding(elder, consent_id):
    bindings = dict(elder.settings.get("authorized_voice_ids", {}))
    if bindings.pop(consent_id, None):
        elder.settings = {**elder.settings, "authorized_voice_ids": bindings}


@router.get("/devices", response_model=Page[DeviceRead])
def devices(elder_id: str, db: DB, user: Actor, page: PageNo = 1, size: PageSize = 20):
    elder_access(db, user, elder_id)
    if user.role != "family":
        raise forbidden()
    return page_of(
        db,
        select(Device).where(Device.elder_id == elder_id).order_by(Device.created_at, Device.id),
        page,
        size,
        DeviceRead.model_validate,
    )


@router.post("/devices", response_model=DeviceRead, status_code=201)
def device_add(elder_id: str, body: DeviceWrite, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    item = Device(elder_id=elder_id, **body.model_dump())
    db.add(item)
    db.flush()
    audit(db, user, elder_id, "device.create", item.id)
    db.commit()
    return item


@router.patch("/devices/{device_id}", response_model=DeviceRead)
def device_edit(elder_id: str, device_id: str, body: DeviceWrite, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    item = scoped(db, Device, elder_id, device_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    audit(db, user, elder_id, "device.edit", item.id)
    db.commit()
    return item
