from fastapi import APIRouter
from sqlalchemy import select

from app.core.errors import Problem, forbidden, missing
from app.dependencies.security import DB, Actor
from app.models.entities import User
from app.repositories.ownership import accessible_elders, audit, elder_access
from app.schemas.contracts import Input
from app.services.workspace import workspace

router = APIRouter(tags=["前端工作区"])


class AdminUserToggle(Input):
    enabled: bool


@router.get("/workspace")
def get_workspace(db: DB, user: Actor, elder_id: str | None = None):
    elder = elder_access(db, user, elder_id) if elder_id else db.scalars(accessible_elders(user).limit(1)).first()
    return workspace(db, user, elder)


@router.patch("/admin/users/{user_id}")
def admin_toggle_user(user_id: str, body: AdminUserToggle, db: DB, user: Actor):
    if user.role != "admin":
        raise forbidden("仅管理员可管理账号状态。")
    if user_id == user.id and not body.enabled:
        raise Problem(400, "cannot_disable_self", "不能停用当前登录的管理员账号。")
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None:
        raise missing("找不到指定账号。")
    target.enabled = body.enabled
    audit(db, user, None, "admin.user.enable" if body.enabled else "admin.user.disable", target.id)
    db.commit()
    return {"id": target.id, "enabled": target.enabled}
