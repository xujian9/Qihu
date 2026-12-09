from typing import Annotated

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import delete, select, update

from app.core.errors import Problem, missing
from app.dependencies.security import DB, Actor
from app.models.entities import FamilyPhoto, MemoryFact, PhotoMemoryLink, PhotoObject, PhotoPerson, User, now
from app.repositories.ownership import audit, elder_access, scoped
from app.schemas.contracts import AlbumRead, Homepage, PhotoPersonWrite, PhotoRead, PhotoWrite
from app.services.memory_revision import invalidate_memory_view
from app.services.personal_memory import fact_scope
from app.services.photo_storage import UPLOAD_LIMIT, normalize_photo

router = APIRouter(prefix="/elders/{elder_id}/photos", tags=["家庭相册"])


def serialize(db: DB, item: FamilyPhoto, request: Request, user: Actor):
    people = [] if user.role == "elder" else db.scalars(
        select(PhotoPerson).where(PhotoPerson.photo_id == item.id).order_by(PhotoPerson.position)
    )
    memory_ids = db.scalars(
        select(PhotoMemoryLink.fact_id)
        .join(MemoryFact)
        .where(
            PhotoMemoryLink.photo_id == item.id,
            MemoryFact.elder_id == item.elder_id,
            MemoryFact.status == "confirmed",
            fact_scope(user),
        )
    )
    author = db.get(User, item.confirmed_by) if item.confirmed_by else None
    content_path = request.url_for("photo_content", elder_id=item.elder_id, photo_id=item.id).path
    return PhotoRead(
        id=item.id,
        title="家庭合照" if user.role == "elder" else item.title,
        takenOn=item.taken_on,
        story="" if user.role == "elder" else item.story,
        people=[PhotoPersonWrite(name=person.name, relation=person.relation) for person in people],
        confirmed=bool(item.confirmed_at and item.confirmed_by),
        confirmedBy=author.display_name if author else None,
        memoryIds=list(memory_ids),
        imageUrl=content_path + "?v=" + item.updated_at.isoformat(timespec="microseconds"),
    )


def visibility(item: FamilyPhoto, user: Actor):
    if user.role == "elder" and not (item.is_home and item.confirmed_at and item.confirmed_by):
        raise missing()


@router.get("", response_model=AlbumRead)
def album(elder_id: str, request: Request, db: DB, user: Actor):
    elder_access(db, user, elder_id)
    query = (
        select(FamilyPhoto)
        .where(FamilyPhoto.elder_id == elder_id)
        .order_by(FamilyPhoto.created_at.desc(), FamilyPhoto.id)
    )
    if user.role == "elder":
        query = query.where(
            FamilyPhoto.is_home.is_(True), FamilyPhoto.confirmed_at.is_not(None), FamilyPhoto.confirmed_by.is_not(None)
        )
    items = list(db.scalars(query))
    return AlbumRead(
        photos=[serialize(db, photo, request, user) for photo in items],
        homepageId=next((item.id for item in items if item.is_home and item.confirmed_by), None),
    )


def form_metadata(metadata: str):
    try:
        return PhotoWrite.model_validate_json(metadata)
    except ValidationError as exc:
        raise Problem(422, "invalid_photo_metadata", "请检查照片标题、日期、人物及记忆字段。") from exc


def write_metadata(db: DB, item: FamilyPhoto, body: PhotoWrite, user: Actor):
    ids = set(body.memoryIds) if body.confirmed else set()
    if ids:
        found = set(
            db.scalars(
                select(MemoryFact.id).where(
                    MemoryFact.id.in_(ids), MemoryFact.elder_id == item.elder_id, MemoryFact.status == "confirmed",
                    fact_scope(user),
                )
            )
        )
        if found != ids:
            raise Problem(422, "photo_memory_scope", "只能关联当前档案中已核实的记忆。")
    item.title = body.title
    item.story = body.story
    item.taken_on = body.takenOn
    item.confirmed_by = user.id if body.confirmed else None
    item.confirmed_at = now() if body.confirmed else None
    item.updated_at = now()
    if not body.confirmed:
        item.is_home = False
    db.execute(delete(PhotoPerson).where(PhotoPerson.photo_id == item.id))
    db.execute(delete(PhotoMemoryLink).where(PhotoMemoryLink.photo_id == item.id))
    db.add_all(
        PhotoPerson(photo_id=item.id, position=index, **person.model_dump()) for index, person in enumerate(body.people)
    )
    db.add_all(PhotoMemoryLink(photo_id=item.id, fact_id=fact_id) for fact_id in ids)


def read_image(file: UploadFile):
    return normalize_photo(file.file.read(UPLOAD_LIMIT + 1), file.content_type)


@router.post("", status_code=201, response_model=PhotoRead)
def create_photo(
    elder_id: str,
    request: Request,
    db: DB,
    user: Actor,
    metadata: Annotated[str, Form(max_length=16000)],
    image: Annotated[UploadFile, File()],
):
    elder_access(db, user, elder_id, write=True)
    if len(list(db.scalars(select(FamilyPhoto.id).where(FamilyPhoto.elder_id == elder_id).limit(20)))) >= 20:
        raise Problem(409, "album_capacity", "相册已达到 20 张照片上限。")
    body = form_metadata(metadata)
    payload = read_image(image)
    photo = FamilyPhoto(elder_id=elder_id, uploader_id=user.id, title=body.title, byte_size=len(payload))
    db.add(photo)
    db.flush()
    db.add(PhotoObject(photo_id=photo.id, payload=payload))
    write_metadata(db, photo, body, user)
    audit(db, user, elder_id, "photo.create", photo.id)
    db.commit()
    return serialize(db, photo, request, user)


@router.put("/homepage", response_model=AlbumRead)
def homepage(elder_id: str, body: Homepage, request: Request, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    photo = scoped(db, FamilyPhoto, elder_id, body.id) if body.id else None
    if photo and not (photo.confirmed_at and photo.confirmed_by):
        raise Problem(409, "photo_unconfirmed", "请先确认照片资料与展示许可。")
    db.execute(
        update(FamilyPhoto).where(FamilyPhoto.elder_id == elder_id, FamilyPhoto.is_home.is_(True)).values(is_home=False)
    )
    if photo:
        photo.is_home = True
    audit(db, user, elder_id, "photo.homepage", body.id)
    invalidate_memory_view(db, elder_id)
    db.commit()
    return album(elder_id, request, db, user)


@router.get("/{photo_id}", response_model=PhotoRead)
def get_photo(elder_id: str, photo_id: str, request: Request, response: Response, db: DB, user: Actor):
    response.headers["Cache-Control"] = "private, no-store"
    elder_access(db, user, elder_id)
    item = scoped(db, FamilyPhoto, elder_id, photo_id)
    visibility(item, user)
    return serialize(db, item, request, user)


@router.patch("/{photo_id}", response_model=PhotoRead)
def edit_photo(elder_id: str, photo_id: str, body: PhotoWrite, request: Request, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    item = scoped(db, FamilyPhoto, elder_id, photo_id)
    write_metadata(db, item, body, user)
    audit(db, user, elder_id, "photo.edit", item.id)
    invalidate_memory_view(db, elder_id)
    db.commit()
    return serialize(db, item, request, user)


@router.put("/{photo_id}/content", response_model=PhotoRead)
def replace_photo(
    elder_id: str,
    photo_id: str,
    request: Request,
    db: DB,
    user: Actor,
    metadata: Annotated[str, Form(max_length=16000)],
    image: Annotated[UploadFile, File()],
):
    elder_access(db, user, elder_id, write=True)
    photo = scoped(db, FamilyPhoto, elder_id, photo_id)
    body = form_metadata(metadata)
    payload = read_image(image)
    binary = db.get(PhotoObject, photo.id)
    if binary is None:
        db.add(PhotoObject(photo_id=photo.id, payload=payload))
    else:
        binary.payload = payload
    photo.byte_size = len(payload)
    write_metadata(db, photo, body, user)
    audit(db, user, elder_id, "photo.replace", photo.id)
    invalidate_memory_view(db, elder_id)
    db.commit()
    return serialize(db, photo, request, user)


@router.get("/{photo_id}/content", name="photo_content", responses={200: {"content": {"image/jpeg": {}}}})
def content(elder_id: str, photo_id: str, db: DB, user: Actor):
    elder_access(db, user, elder_id)
    photo = scoped(db, FamilyPhoto, elder_id, photo_id)
    visibility(photo, user)
    binary = db.get(PhotoObject, photo.id)
    if binary is None:
        raise missing()
    return Response(
        binary.payload,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": 'inline; filename="family-photo.jpg"',
        },
    )


@router.delete("/{photo_id}", status_code=204)
def delete_photo(elder_id: str, photo_id: str, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True)
    db.delete(scoped(db, FamilyPhoto, elder_id, photo_id))
    audit(db, user, elder_id, "photo.delete", photo_id)
    invalidate_memory_view(db, elder_id)
    db.commit()
