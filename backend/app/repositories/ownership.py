from typing import Annotated

from fastapi import Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import forbidden, missing
from app.models.entities import AuditLog, Elder, FamilyRelation, User

PageNo = Annotated[int, Query(ge=1, le=100000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def page_of(db: Session, query, page: int, size: int, serialize, *, rows: bool = False):
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    result = db.execute(query.offset((page - 1) * size).limit(size))
    return {
        "items": [serialize(item) for item in (result if rows else result.scalars())],
        "total": total,
        "page": page,
        "size": size,
    }


def accessible_elders(user: User):
    roles = ["self"] if user.role == "elder" else ["owner", "manager", "viewer"] if user.role == "family" else []
    return (
        select(Elder)
        .join(FamilyRelation, FamilyRelation.elder_id == Elder.id)
        .where(
            FamilyRelation.user_id == user.id,
            FamilyRelation.revoked_at.is_(None),
            FamilyRelation.permission.in_(roles),
        )
        .order_by(Elder.created_at, Elder.id)
    )


def elder_access(db: Session, user: User, elder_id: str, *, write=False, owner=False, self_write=False, serialize=False,
                 lock_write=True):
    query = select(FamilyRelation).where(
        FamilyRelation.elder_id == elder_id, FamilyRelation.user_id == user.id, FamilyRelation.revoked_at.is_(None)
    )
    relation = db.scalar(query)
    if relation is None or user.role == "admin":
        raise missing("没有找到可访问的老人档案。")
    locked = serialize or (write and lock_write)
    elder = db.get(Elder, elder_id, with_for_update=locked)
    if locked:
        relation = db.scalar(query.with_for_update().execution_options(populate_existing=True))
    if elder is None or relation is None or relation.permission == "contact":
        raise missing("没有找到可访问的老人档案。")
    if owner and relation.permission != "owner":
        raise forbidden()
    if write and relation.permission not in ({"owner", "manager", "self"} if self_write else {"owner", "manager"}):
        raise forbidden()
    return elder


def scoped(db: Session, model, elder_id: str, item_id: str):
    item = db.scalar(select(model).where(model.id == item_id, model.elder_id == elder_id))
    if item is None:
        raise missing()
    return item


def audit(db: Session, actor: User, elder_id: str | None, action: str, resource_id: str | None = None):
    db.add(AuditLog(actor_id=actor.id, elder_id=elder_id, action=action, resource_id=resource_id))
