from fastapi import APIRouter

from app.dependencies.security import DB, Actor
from app.repositories.ownership import accessible_elders, elder_access
from app.services.workspace import workspace

router = APIRouter(tags=["前端工作区"])


@router.get("/workspace")
def get_workspace(db: DB, user: Actor, elder_id: str | None = None):
    elder = elder_access(db, user, elder_id) if elder_id else db.scalars(accessible_elders(user).limit(1)).first()
    return workspace(db, user, elder)
