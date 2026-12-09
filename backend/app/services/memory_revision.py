from uuid import uuid4

from app.models.entities import Elder

REVISION = "memory_view_revision"


def invalidate_memory_view(db, elder_id):
    elder = db.get(Elder, elder_id)
    elder.settings = {**elder.settings, REVISION: uuid4().hex}
