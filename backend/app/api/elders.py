from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.auth import account
from app.core.errors import Problem, forbidden, missing
from app.dependencies.security import DB, Actor
from app.models.entities import Elder, FamilyRelation, now
from app.repositories.ownership import PageNo, PageSize, accessible_elders, audit, elder_access, page_of, scoped
from app.schemas.contracts import (
    Account,
    ElderPatch,
    ElderRead,
    ElderWrite,
    Invite,
    InviteCode,
    InviteRedeem,
    Page,
    PreferencesWrite,
    ProfileWrite,
    RelationRead,
    RelationWrite,
)
from app.services.care_planning import invalidate_authority
from app.services.memory_revision import invalidate_memory_view
from app.services.personal_memory import dirty, sync

router = APIRouter(tags=["老人档案与家庭"])


@router.put("/elders/{elder_id}/profile", response_model=ElderRead)
def save_profile(elder_id: str, body: ProfileWrite, db: DB, user: Actor):
    elder = elder_access(db, user, elder_id, write=True, owner=True)
    contacts = {
        item.id: item
        for item in db.scalars(
            select(FamilyRelation).where(
                FamilyRelation.elder_id == elder_id,
                FamilyRelation.user_id.is_(None),
                FamilyRelation.revoked_at.is_(None),
            )
        )
    }
    for input_contact in body.contacts:
        fields = input_contact.model_dump(exclude={"id"})
        if input_contact.id is None:
            db.add(FamilyRelation(elder_id=elder_id, **fields))
        elif input_contact.id in contacts:
            row = contacts.pop(input_contact.id)
            for key, value in fields.items():
                setattr(row, key, value)
        else:
            raise missing("联系人已变更，请刷新档案。")
    for contact in contacts.values():
        db.delete(contact)
    for key, value in body.model_dump(exclude={"contacts"}, exclude_unset=True).items():
        setattr(elder, key, value)
    audit(db, user, elder_id, "elder.profile.edit", elder_id)
    db.commit()
    return elder


@router.get("/elders", response_model=Page[ElderRead])
def list_elders(db: DB, user: Actor, page: PageNo = 1, size: PageSize = 20):
    return page_of(db, accessible_elders(user), page, size, ElderRead.model_validate)


@router.post("/elders", status_code=201, response_model=ElderRead)
def create_elder(body: ElderWrite, db: DB, user: Actor):
    if user.role != "family":
        raise forbidden()
    elder = Elder(**body.model_dump())
    db.add(elder)
    db.flush()
    db.add(
        FamilyRelation(
            elder_id=elder.id, user_id=user.id, name=user.display_name, relation="照护家属", permission="owner"
        )
    )
    audit(db, user, elder.id, "elder.create", elder.id)
    db.commit()
    return elder


@router.get("/elders/{elder_id}", response_model=ElderRead)
def get_elder(elder_id: str, db: DB, user: Actor):
    return elder_access(db, user, elder_id)


@router.patch("/elders/{elder_id}", response_model=ElderRead)
def edit_elder(elder_id: str, body: ElderPatch, db: DB, user: Actor):
    elder = elder_access(db, user, elder_id, write=True)
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is not None or key in {"age", "birth_date"}:
            setattr(elder, key, value)
    audit(db, user, elder_id, "elder.edit", elder_id)
    db.commit()
    return elder


@router.delete("/elders/{elder_id}", status_code=204)
def delete_elder(elder_id: str, request: Request, db: DB, user: Actor):
    elder = elder_access(db, user, elder_id, write=True, owner=True)
    audit(db, user, None, "elder.delete")
    db.delete(elder)
    dirty(db, elder_id, deleted=True)
    db.commit()
    sync(db, request.app.state.anima_index, elder_id)


@router.get("/elders/{elder_id}/family", response_model=Page[RelationRead])
def family_list(elder_id: str, db: DB, user: Actor, page: PageNo = 1, size: PageSize = 20):
    elder_access(db, user, elder_id)
    query = (
        select(FamilyRelation)
        .where(
            FamilyRelation.elder_id == elder_id,
            FamilyRelation.revoked_at.is_(None),
            FamilyRelation.permission != "self",
        )
        .order_by(FamilyRelation.created_at, FamilyRelation.id)
    )
    return page_of(db, query, page, size, RelationRead.model_validate)


@router.post("/elders/{elder_id}/family", status_code=201, response_model=RelationRead)
def family_add(elder_id: str, body: RelationWrite, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    relation = FamilyRelation(elder_id=elder_id, **body.model_dump())
    db.add(relation)
    db.flush()
    audit(db, user, elder_id, "family.create", relation.id)
    db.commit()
    return relation


@router.patch("/elders/{elder_id}/family/{relation_id}", response_model=RelationRead)
def family_edit(elder_id: str, relation_id: str, body: RelationWrite, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, owner=True)
    relation = scoped(db, FamilyRelation, elder_id, relation_id)
    if relation.permission in {"owner", "manager"} and body.permission not in {"owner", "manager"}:
        invalidate_authority(db, elder_id, relation.user_id, user.id)
    for key, value in body.model_dump().items():
        setattr(relation, key, value)
    audit(db, user, elder_id, "family.edit", relation.id)
    invalidate_memory_view(db, elder_id)
    db.commit()
    return relation


@router.delete("/elders/{elder_id}/family/{relation_id}", status_code=204)
def family_revoke(elder_id: str, relation_id: str, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, owner=True)
    relation = scoped(db, FamilyRelation, elder_id, relation_id)
    if relation.permission == "owner":
        raise Problem(409, "owner_required", "不能撤销档案所有者。")
    if relation.permission == "self" and relation.user_id:
        raise forbidden("已绑定的老人本人不能由家属解除绑定。")
    relation.revoked_at = now()
    relation.invite_digest = None
    relation.invite_expires_at = None
    invalidate_authority(db, elder_id, relation.user_id, user.id)
    audit(db, user, elder_id, "family.revoke", relation.id)
    invalidate_memory_view(db, elder_id)
    db.commit()


@router.post("/elders/{elder_id}/family/{relation_id}/invite", response_model=InviteCode)
def family_invite(elder_id: str, relation_id: str, body: Invite, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, owner=True)
    relation = scoped(db, FamilyRelation, elder_id, relation_id)
    if relation.user_id is not None or relation.revoked_at:
        raise Problem(409, "relation_unavailable", "请选择尚未绑定的联系人。")
    if body.permission == "self":
        check_self_binding(db, elder_id)
    token = token_urlsafe(32)
    relation.permission = body.permission
    relation.invite_digest = sha256(token.encode()).hexdigest()
    relation.invite_expires_at = now() + timedelta(hours=24)
    audit(db, user, elder_id, "family.invite", relation.id)
    db.commit()
    return InviteCode(token=token, expires_at=relation.invite_expires_at)


def check_self_binding(db: DB, elder_id: str):
    if db.scalar(select(FamilyRelation.id).where(
        FamilyRelation.elder_id == elder_id, FamilyRelation.permission == "self",
        FamilyRelation.user_id.is_not(None), FamilyRelation.revoked_at.is_(None),
    ).limit(1)):
        raise Problem(409, "elder_already_bound", "该档案已经绑定老人本人。")


@router.post("/family/invitations/redeem", response_model=Account)
def redeem(body: InviteRedeem, db: DB, user: Actor):
    digest = sha256(body.token.encode()).hexdigest()
    query = select(FamilyRelation).where(FamilyRelation.invite_digest == digest)
    elder_id = db.scalar(select(FamilyRelation.elder_id).where(FamilyRelation.invite_digest == digest))
    if not elder_id or not db.get(Elder, elder_id, with_for_update=True):
        raise missing("邀请不存在或已失效。")
    relation = db.scalar(query.with_for_update())
    if relation is None or relation.revoked_at or not relation.invite_expires_at or relation.invite_expires_at <= now():
        raise missing("邀请不存在或已失效。")
    if user.role != ("elder" if relation.permission == "self" else "family"):
        raise forbidden("该邀请与当前账号身份不匹配。")
    if relation.permission == "self":
        check_self_binding(db, relation.elder_id)
    relation.user_id = user.id
    relation.invite_digest = None
    relation.invite_expires_at = None
    audit(db, user, relation.elder_id, "family.redeem", relation.id)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Problem(409, "relation_exists", "该账号已在此照护档案中。") from exc
    return account(db, user).model_copy(update={"elderId": relation.elder_id})


@router.patch("/elders/{elder_id}/preferences", response_model=PreferencesWrite)
def preferences(elder_id: str, body: PreferencesWrite, db: DB, user: Actor):
    elder = elder_access(db, user, elder_id, write=True)
    elder.settings = {**elder.settings, **body.model_dump(exclude_none=True)}
    audit(db, user, elder_id, "preferences.edit", elder.id)
    db.commit()
    return {key: elder.settings[key] for key in PreferencesWrite.model_fields if key in elder.settings}
