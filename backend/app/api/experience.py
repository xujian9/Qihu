import logging
import re
from asyncio import FIRST_COMPLETED, CancelledError, create_task, timeout, wait
from contextlib import aclosing, suppress
from io import BytesIO
from threading import Event
from time import perf_counter, time
from typing import Annotated, Literal
from wave import Error as WaveError
from wave import open as open_wave

from anyio import CancelScope
from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import StringConstraints, ValidationError
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.agents.care_graph import Tools, run_graph, safety, task_record
from app.api.memory import conversation_access, self_access
from app.api.photos import visibility
from app.core.errors import Problem, forbidden, missing
from app.dependencies.security import COOKIE, DB, Actor, rate_limit, redis_call, unauthorized
from app.models.entities import (
    FamilyPhoto,
    FamilyRelation,
    MemoryCandidate,
    MemoryFact,
    PhotoMemoryLink,
    PhotoObject,
    VoiceConsent,
    now,
)
from app.repositories.ownership import PageNo, PageSize, audit, elder_access, page_of, scoped
from app.schemas.contracts import Category, Input, Note, PhotoQuestion, PhotoSpeech
from app.services import session_trace, video_session
from app.services.clock import local_day
from app.services.companion_context import TurnContext
from app.services.companion_preferences import (
    PREFERENCE_KEY,
    CompanionPreferences,
    Cue,
    EmotionCorrection,
    EmotionUpdate,
    PreferenceDelegate,
    settings_for,
)
from app.services.companion_text import TextModelUnavailable
from app.services.dialect_asr import CANTONESE
from app.services.dialect_metrics import FIELDS
from app.services.episodes import summaries
from app.services.image_session import get_image_session_store
from app.services.multimodal_context import TurnInput, elapsed_ms
from app.services.personal_memory import OUT_OF_SCOPE, SENSITIVE, fact_scope, public_memory
from app.services.photo_speech import compare_colors, consume, stated_object
from app.services.safety_escalation import record_safety_triage_event

router = APIRouter(prefix="/elders/{elder_id}", tags=["个性化陪伴"])
log = logging.getLogger("uvicorn.error")
IMAGE_LIMIT = 4 * 1024 * 1024
AI_PREVIEW = "您好，我是栖护 AI 陪伴助手。您正在听的是合成语音。"
MEMORY_SHARE_CUE = re.compile(
    r"(?:以前|曾经|那年|小时候|当年|去年|前年|老早|记得).{0,18}(?:拍的|照的|合照|一起)"
    r"|(?:和|跟)(?:女儿|儿子|老伴|爱人|家人|孙女|孙子|外孙|老友|朋友).{0,14}(?:拍的|照的|一起)"
)


class PhotoStoryProposal(Input):
    story: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=300)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] = "照片回忆"
    category: Category = "家庭故事"


class VoiceEnrollment(Input):
    voice_id: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_.-]{1,100}$")]
    agreed_to_ai_preview: Literal[True]


class VideoOffer(Input):
    sdp: Annotated[str, StringConstraints(min_length=12, max_length=16384)]


def available_editor(db, elder_id, relation_id):
    if not relation_id:
        return None
    return db.scalar(select(FamilyRelation).where(
        FamilyRelation.id == relation_id, FamilyRelation.elder_id == elder_id,
        FamilyRelation.revoked_at.is_(None), FamilyRelation.user_id.is_not(None),
        FamilyRelation.permission.in_(("owner", "manager", "viewer")),
    ))


def preference_access(db, user, elder_id, *, lock=False):
    elder = elder_access(db, user, elder_id, serialize=lock)
    record = settings_for(elder)
    editor = available_editor(db, elder_id, record.family_editor_id)
    if user.role != "elder" and (editor is None or editor.user_id != user.id):
        raise forbidden("需要老人本人授权后才能查看或调整陪伴偏好。")
    return elder, record, editor


def preference_response(record, user, editor):
    result = {"preferences": record.preferences}
    if user.role == "elder":
        result.update(emotion_enabled=record.emotion_enabled, family_editor_id=editor.id if editor else None)
    return result


def store(db, elder, record, user, action):
    elder.settings = {**elder.settings, PREFERENCE_KEY: record.model_dump(mode="json")}
    audit(db, user, elder.id, action, elder.id)
    db.commit()


@router.get("/companion-preferences")
def preferences(elder_id: str, db: DB, user: Actor):
    _, record, editor = preference_access(db, user, elder_id)
    return preference_response(record, user, editor)


@router.put("/companion-preferences")
def update_preferences(elder_id: str, body: CompanionPreferences, db: DB, user: Actor):
    elder, record, editor = preference_access(db, user, elder_id, lock=True)
    record.preferences = body
    store(db, elder, record, user, "companion.preferences.edit")
    return preference_response(record, user, editor)


@router.delete("/companion-preferences", status_code=204)
def reset_preferences(elder_id: str, db: DB, user: Actor):
    self_access(db, user, elder_id)
    elder, record, _ = preference_access(db, user, elder_id, lock=True)
    record.preferences = CompanionPreferences()
    record.family_editor_id = None
    record.emotion_enabled = False
    record.emotion_generation += 1
    store(db, elder, record, user, "companion.preferences.reset")


@router.put("/companion-preferences/delegate")
def delegate_preferences(elder_id: str, body: PreferenceDelegate, db: DB, user: Actor):
    self_access(db, user, elder_id)
    elder, record, _ = preference_access(db, user, elder_id, lock=True)
    editor = available_editor(db, elder_id, body.relation_id)
    if body.relation_id and not editor:
        raise missing("找不到可授权的家属账号。")
    record.family_editor_id = editor.id if editor else None
    store(db, elder, record, user, "companion.preferences.delegate")
    return preference_response(record, user, editor)


@router.put("/companion-preferences/emotion")
def enable_emotion(elder_id: str, body: EmotionUpdate, db: DB, user: Actor):
    self_access(db, user, elder_id)
    elder, record, editor = preference_access(db, user, elder_id, lock=True)
    record.emotion_enabled = body.enabled
    record.emotion_generation += 1
    store(db, elder, record, user, "companion.cue.enable" if body.enabled else "companion.cue.disable")
    return preference_response(record, user, editor)


@router.put("/conversations/{conversation_id}/emotion")
def correct_emotion(elder_id: str, conversation_id: str, body: EmotionCorrection, request: Request, db: DB, user: Actor):
    if user.role != "elder":
        raise forbidden()
    elder_access(db, user, elder_id)
    conversation_access(db, user, elder_id, conversation_id)
    context = TurnContext(request, user.id, elder_id, conversation_id)
    with context.single_turn():
        _, record, _ = preference_access(db, user, elder_id, lock=True)
        if not record.emotion_enabled:
            raise forbidden("请先开启短时心情反馈。")
        cue = Cue(body.mood, "corrected", time())
        context.set_cue(record.emotion_generation, cue)
        return cue.public()


@router.delete("/conversations/{conversation_id}/emotion", status_code=204)
def forget_emotion(elder_id: str, conversation_id: str, request: Request, db: DB, user: Actor):
    if user.role != "elder":
        raise forbidden()
    elder_access(db, user, elder_id)
    conversation_access(db, user, elder_id, conversation_id)
    context = TurnContext(request, user.id, elder_id, conversation_id)
    with context.single_turn():
        _, record, _ = preference_access(db, user, elder_id, lock=True)
        context.clear_cue(record.emotion_generation)


@router.get("/memory-timeline")
def timeline(
    elder_id: str,
    db: DB,
    user: Actor,
    page: PageNo = 1,
    size: PageSize = 20,
    include_revoked: bool = False,
):
    elder_access(db, user, elder_id, serialize=True)
    observed = MemoryCandidate.source_at
    source_kind = MemoryCandidate.source_kind
    allowed_statuses = ("confirmed", "revoked") if (include_revoked and user.role == "elder") else ("confirmed",)
    query = (
        select(MemoryFact, observed, source_kind)
        .outerjoin(MemoryCandidate, MemoryFact.candidate_id == MemoryCandidate.id)
        .where(
            MemoryFact.elder_id == elder_id,
            MemoryFact.status.in_(allowed_statuses),
            fact_scope(user),
        )
        .order_by(observed.desc(), MemoryFact.confirmed_at.desc(), MemoryFact.id)
    )

    def row(values):
        fact, source_at, kind = values
        if SENSITIVE.search(fact.title + fact.content):
            return None
        return {
            "id": fact.id,
            "title": fact.title,
            "category": fact.category,
            "description": fact.content[:200],
            "source_kind": kind or "manual",
            "status": fact.status,
            "observed_at": source_at,
            "confirmed_at": fact.confirmed_at,
            "updated_at": fact.updated_at,
            "revision": fact.revision,
        }

    rows = page_of(db, query, page, size, row, rows=True)
    rows["items"] = [item for item in rows["items"] if item is not None]
    return rows


@router.get("/memory-episodes")
def memory_episodes(elder_id: str, db: DB, user: Actor, query: Annotated[str, Query(max_length=80)] = ""):
    elder_access(db, user, elder_id, serialize=True)
    return summaries(db, user, elder_id, query.strip())


@router.get("/companion-media")
def media_status(elder_id: str, request: Request, db: DB, user: Actor):
    elder_access(db, user, elder_id)
    video = getattr(request.app.state, "p7_video_provider", None)
    vision = getattr(request.app.state, "p7_vision_provider", None)
    asr = getattr(request.app.state, "stream_asr", None)
    voice = getattr(request.app.state, "p7_voice_provider", None)
    return {"speech": "local_stream" if getattr(request.app.state, "local_speech", None) else "browser",
            **({"asr": "configured", "asr_languages": getattr(asr, "languages", ("zh-CN", "zh-HK", "en-US"))} if asr else {}),
            "image": "local_inspection",
            **({"vision": getattr(vision, "mode", "test_provider")}
               if vision and (not hasattr(vision, "ready") or vision.ready()) else {}),
            "authorized_voice": getattr(voice, "mode", "test_provider") if voice else "unconfigured",
            "video": ("live" if video_session.is_live(video) else "test_provider")
            if user.role == "elder" and video_session.available(video, elder_id) else "unconfigured"}


@router.get("/companion-media/dialect-quality")
def dialect_quality(elder_id: str, request: Request, db: DB, user: Actor):
    preference_access(db, user, elder_id, lock=True)
    cache = request.app.state.cache
    values = redis_call(cache.hmget, f"qihu:dialect:quality:{elder_id}", FIELDS)
    provider = getattr(request.app.state, "stream_asr", None)
    return dict(zip(FIELDS, (int(value or 0) for value in values), strict=True)) | {
        "available": "zh-HK" in getattr(provider, "languages", ()),
    }


@router.post("/companion-media/video-sessions", status_code=201)
def start_video(elder_id: str, request: Request, db: DB, user: Actor):
    if user.role != "elder":
        raise forbidden()
    elder_access(db, user, elder_id)
    rate_limit(request, "companion_video", 8)
    actor_id = user.id
    db.rollback()
    session_id = video_session.start(request, actor_id, elder_id)
    provider = request.app.state.p7_video_provider
    if video_session.is_live(provider):
        if video_session.is_managed(provider):
            return {"session_id": session_id, "mode": "live", "transport": "managed_rtc"}
        if video_session.is_rtc(provider):
            return {"session_id": session_id, "mode": "live", "transport": "rtc"}
        return {"session_id": session_id, "mode": "live",
                "playback_url": str(request.url_for("video_playback", elder_id=elder_id, session_id=session_id).path)}
    return {"session_id": session_id, "mode": "test_provider"}


@router.post("/companion-media/video-sessions/{session_id}/managed-rtc")
async def managed_video_join(elder_id: str, session_id: str, request: Request, response: Response, db: DB, user: Actor):
    if user.role != "elder":
        raise forbidden()
    actor_id = user.id
    db.rollback()
    token = request.cookies.get(COOKIE)
    provider = getattr(request.app.state, "p7_video_provider", None)

    async def authorize():
        return await run_in_threadpool(video_session.verify, request, token, actor_id, elder_id, session_id)

    if (len(session_id) != 32 or not video_session.is_managed(provider) or not provider.permits(elder_id)
            or not await authorize()):
        raise missing()
    rate_limit(request, "companion_rtc", 8)

    async def disconnected():
        while (await request.receive())["type"] != "http.disconnect":
            pass

    join = create_task(provider.join(session_id, authorize))
    watcher = create_task(disconnected())
    try:
        done, _ = await wait({join, watcher}, return_when=FIRST_COMPLETED)
        if watcher in done:
            with CancelScope(shield=True):
                join.cancel()
                with suppress(CancelledError, OSError):
                    await join
                await provider.close(session_id)
            return Response(status_code=499)
        credentials = join.result()
        if not await authorize():
            await provider.close(session_id)
            raise missing()
        response.headers["Cache-Control"] = "no-store"
        return credentials
    except (OSError, TimeoutError) as exc:
        raise Problem(503, "video_unavailable", "视频连接失败，可继续使用语音。") from exc
    finally:
        watcher.cancel()
        with suppress(CancelledError):
            await watcher
        if not join.done():
            join.cancel()
            with CancelScope(shield=True), suppress(CancelledError, OSError):
                await join


@router.get("/companion-media/video-sessions/{session_id}/managed-rtc")
async def managed_video_status(elder_id: str, session_id: str, request: Request, response: Response, user: Actor):
    provider = getattr(request.app.state, "p7_video_provider", None)
    if (len(session_id) != 32 or not video_session.is_managed(provider)
            or not await run_in_threadpool(video_session.verify, request, request.cookies.get(COOKIE),
                                           user.id, elder_id, session_id)):
        raise missing()
    response.headers["Cache-Control"] = "no-store"
    return provider.status(session_id)


@router.post("/companion-media/video-sessions/{session_id}/rtc")
async def video_offer(elder_id: str, session_id: str, body: VideoOffer, request: Request,
                      response: Response, db: DB, user: Actor):
    def authorize():
        self_access(db, user, elder_id)
        actor_id = user.id
        if redis_call(request.app.state.cache.get, f"qihu:session:{request.state.sid}") != actor_id:
            raise unauthorized()
        if len(session_id) != 32 or not video_session.active(request, actor_id, elder_id, session_id):
            raise missing()
        db.rollback()

    await run_in_threadpool(authorize)
    provider = getattr(request.app.state, "p7_video_provider", None)
    if not video_session.is_live(provider) or not video_session.is_rtc(provider):
        raise missing()
    rate_limit(request, "companion_rtc", 8)
    if not body.sdp.startswith("v=0"):
        raise Problem(422, "invalid_video_offer", "视频连接信息无效。")

    async def disconnected():
        while (await request.receive())["type"] != "http.disconnect":
            pass

    job = create_task(provider.answer_offer(session_id, body.sdp))
    watcher = create_task(disconnected())
    try:
        async with timeout(8):
            done, _ = await wait({job, watcher}, return_when=FIRST_COMPLETED)
            if watcher in done:
                return Response(status_code=499)
            answer = job.result()
    except (OSError, TimeoutError) as exc:
        raise Problem(503, "video_unavailable", "视频连接失败，可继续使用语音。") from exc
    finally:
        job.cancel()
        watcher.cancel()
        with suppress(CancelledError, OSError, TimeoutError):
            await job
        with suppress(CancelledError):
            await watcher
    await run_in_threadpool(authorize)
    response.headers["Cache-Control"] = "no-store"
    return {"type": "answer", "sdp": answer}


@router.get("/companion-media/video-sessions/{session_id}/playback")
def video_playback(elder_id: str, session_id: str, request: Request, db: DB, user: Actor):
    self_access(db, user, elder_id)
    actor_id, auth_id = user.id, request.state.sid
    provider = getattr(request.app.state, "p7_video_provider", None)
    if (not video_session.is_live(provider) or not callable(getattr(provider, "playback", None))
            or not video_session.active(request, actor_id, elder_id, session_id)):
        raise missing("没有可以播放的视频会话。")
    stream_key = video_session.key(request, actor_id, elder_id, session_id) + ":stream"
    if not redis_call(request.app.state.cache.set, stream_key, "active", nx=True, ex=video_session.VIDEO_TTL):
        raise Problem(409, "video_already_playing", "这段视频正在播放。")
    db.rollback()

    async def stream():
        try:
            async with timeout(video_session.VIDEO_TTL - 30), aclosing(provider.playback(session_id)) as source:
                async for chunk in source:
                    if (redis_call(request.app.state.cache.get, f"qihu:session:{auth_id}") != actor_id
                            or not video_session.active(request, actor_id, elder_id, session_id)):
                        break
                    yield chunk
        except (OSError, TimeoutError, Problem):
            return
        finally:
            with CancelScope(shield=True), suppress(Problem):
                await run_in_threadpool(video_session.close, request, actor_id, elder_id, session_id)

    return StreamingResponse(stream(), media_type="video/webm", headers={"Cache-Control": "no-store"})


@router.delete("/companion-media/video-sessions/{session_id}", status_code=204)
def close_video(elder_id: str, session_id: str, request: Request, db: DB, user: Actor):
    if user.role != "elder":
        raise forbidden()
    elder_access(db, user, elder_id)
    actor_id = user.id
    db.rollback()
    if len(session_id) <= 40:
        video_session.close(request, actor_id, elder_id, session_id)


@router.post("/companion-media/video-sessions/{session_id}/interrupt", status_code=204)
def interrupt_video(elder_id: str, session_id: str, request: Request, db: DB, user: Actor):
    self_access(db, user, elder_id)
    if len(session_id) != 32:
        raise missing()
    actor_id = user.id
    db.rollback()
    video_session.interrupt(request, actor_id, elder_id, session_id)


@router.get("/companion-media/voices")
def usable_voices(elder_id: str, db: DB, user: Actor):
    elder = elder_access(db, user, elder_id)
    if user.role != "elder":
        raise forbidden()
    bindings = elder.settings.get("authorized_voice_ids", {})
    items = db.scalars(select(VoiceConsent).where(
        VoiceConsent.elder_id == elder_id, VoiceConsent.id.in_(bindings),
        VoiceConsent.status == "granted", VoiceConsent.revoked_at.is_(None), VoiceConsent.expires_on >= local_day(),
    ).order_by(VoiceConsent.created_at.desc()).limit(30))
    return [{"id": item.id, "speaker": item.speaker} for item in items
            if available_speaker(db, elder_id, item.speaker_id)]


@router.get("/companion-media/my-voice-requests")
def my_voice_requests(elder_id: str, db: DB, user: Actor):
    elder_access(db, user, elder_id)
    if user.role != "family":
        raise forbidden()
    items = db.scalars(select(VoiceConsent).where(
        VoiceConsent.elder_id == elder_id, VoiceConsent.speaker_id == user.id,
        VoiceConsent.status.in_(("pending", "granted")), VoiceConsent.expires_on >= local_day(),
    ).order_by(VoiceConsent.created_at.desc()).limit(30))
    return [{"id": item.id, "scope": item.purpose, "status": item.status, "expires": item.expires_on} for item in items]


@router.post("/companion-image")
def inspect_image(
    elder_id: str,
    request: Request,
    db: DB,
    user: Actor,
    file: Annotated[UploadFile, File()],
    keep_session: Annotated[bool, Form()] = False,
    conversation_id: Annotated[str | None, Form(max_length=36)] = None,
):
    if keep_session:
        self_access(db, user, elder_id)
        if conversation_id:
            conversation_access(db, user, elder_id, conversation_id)
    else:
        elder_access(db, user, elder_id)
    rate_limit(request, "companion_image", 20)
    raw_bytes = file.file.read(IMAGE_LIMIT + 1)
    file.file.close()
    size_bytes = len(raw_bytes)
    cleaned, metadata = clean_image(raw_bytes, for_inference=keep_session)
    if not keep_session:
        return metadata
    store = get_image_session_store(request.app)
    entry = store.store(
        elder_id=elder_id,
        actor_id=user.id,
        image_bytes=cleaned,
        metadata={**metadata, "size_bytes": size_bytes, "filename": (file.filename or "photo.jpg")[:120]},
        conversation_id=conversation_id,
    )
    req_id = getattr(request.state, "request_id", "image")
    log.info(
        "image_upload request_id=%s elder_id=%s image_id=%s format=%s width=%s height=%s size_bytes=%s",
        req_id, elder_id, entry.image_id, metadata["format"], metadata["width"], metadata["height"], size_bytes,
    )
    return {
        **metadata,
        "image_id": entry.image_id,
        "size_bytes": size_bytes,
        "filename": entry.metadata["filename"],
    }


@router.delete("/companion-image/{image_id}")
def delete_session_image(elder_id: str, image_id: str, request: Request, db: DB, user: Actor):
    self_access(db, user, elder_id)
    removed = get_image_session_store(request.app).delete(image_id, elder_id=elder_id)
    return {"deleted": removed}


@router.post("/companion-image/{image_id}/propose-memory")
def propose_photo_memory(
    elder_id: str,
    image_id: str,
    body: PhotoStoryProposal,
    request: Request,
    db: DB,
    user: Actor,
):
    self_access(db, user, elder_id)
    entry = get_image_session_store(request.app).get(image_id, elder_id=elder_id)
    if entry is None:
        raise Problem(404, "image_not_found", "这张照片已失效或无权访问，请重新选择照片。")
    story = body.story.strip()
    if SENSITIVE.search(story):
        raise Problem(422, "memory_sensitive", "这段照片故事可能包含敏感资料，暂不保存为个人记忆。")
    if OUT_OF_SCOPE.search(story):
        raise Problem(422, "memory_out_of_scope", "请用肯定、确定的陈述来记录照片回忆，不记录猜测或否定内容。")
    normalized_content = story if story.startswith("老人") else f"老人照片回忆：{story}"
    duplicate = db.scalar(
        select(MemoryCandidate)
        .where(
            MemoryCandidate.elder_id == elder_id,
            MemoryCandidate.author_id == user.id,
            MemoryCandidate.status == "pending",
            MemoryCandidate.content == normalized_content,
        )
        .limit(1)
    )
    if duplicate is not None:
        return {
            "status": "candidate_pending",
            "candidate": public_memory(db, user, duplicate),
            "image_ref": image_id[:8],
            "memory_saved": False,
        }
    candidate = MemoryCandidate(
        elder_id=elder_id,
        author_id=user.id,
        source_at=now(),
        source_excerpt=f"[照片会话:{image_id[:8]}] {story}",
        source_kind="photo_story",
        category=body.category,
        title=body.title,
        content=normalized_content,
    )
    db.add(candidate)
    db.flush()
    audit(db, user, elder_id, "memory.candidate.create", candidate.id)
    db.commit()
    db.refresh(candidate)
    log.info(
        "photo_memory_proposed request_id=%s elder_id=%s image_id=%s candidate_id=%s",
        getattr(request.state, "request_id", "image"), elder_id, image_id, candidate.id,
    )
    return {
        "status": "candidate_pending",
        "candidate": public_memory(db, user, candidate),
        "image_ref": image_id[:8],
        "memory_saved": False,
    }


def decode_image(file: UploadFile, *, for_inference=False):
    try:
        content = file.file.read(IMAGE_LIMIT + 1)
        return clean_image(content, for_inference=for_inference)
    except OSError as exc:
        raise Problem(422, "image_invalid", "图片无法读取。") from exc
    finally:
        file.file.close()


def clean_image(content: bytes, *, for_inference=False):
    try:
        if len(content) > IMAGE_LIMIT:
            raise Problem(413, "image_size", "请选择 4 MB 以内的图片。")
        with Image.open(BytesIO(content), formats=("JPEG", "PNG", "WEBP")) as image:
            width, height = image.size
            if width * height > 12_000_000 or getattr(image, "is_animated", False):
                raise Problem(422, "image_dimensions", "请选择 1200 万像素以内的单张照片。")
            image.load()
            if for_inference:
                # Encode pixels only so a model adapter cannot read EXIF or embedded comments.
                corrected = ImageOps.exif_transpose(image)
                corrected.thumbnail((512, 512), Image.Resampling.LANCZOS)
                rgba = corrected.convert("RGBA")
                resized = Image.new("RGB", rgba.size, "white")
                resized.paste(rgba, mask=rgba.getchannel("A"))
                encoded = BytesIO()
                resized.save(encoded, "JPEG", quality=90, subsampling=0)
                content = encoded.getvalue()
            return content, {"source": "image_file", "width": width, "height": height, "format": image.format,
                             "orientation": "横图" if width > height else "竖图" if width < height else "方图"}
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise Problem(422, "image_invalid", "图片无法读取，请选择 JPEG、PNG 或 WebP 照片。") from exc


@router.post("/companion-image/question")
def image_question(
    elder_id: str,
    request: Request,
    response: Response,
    db: DB,
    user: Actor,
    question: Annotated[str, Form(min_length=1, max_length=300)],
    file: Annotated[UploadFile | None, File()] = None,
    image_id: Annotated[str | None, Form(max_length=64)] = None,
    conversation_id: Annotated[str | None, Form(max_length=36)] = None,
    speech: Annotated[str | None, Form(max_length=2500)] = None,
):
    response.headers["Cache-Control"] = "no-store"
    self_access(db, user, elder_id)
    if file is None and not image_id:
        raise Problem(422, "image_required", "请先选择一张照片，再发送图片问题。")
    try:
        spoken = PhotoSpeech.model_validate_json(speech) if speech is not None else None
    except ValidationError:
        raise Problem(422, "photo_speech_invalid", "请先核对转写，再发送图片问题。") from None

    store = get_image_session_store(request.app)
    session_entry = None
    if image_id:
        session_entry = store.get(image_id, elder_id=elder_id)
        if session_entry is None:
            raise Problem(404, "image_not_found", "这张照片已失效或无权访问，请重新选择照片。")

    def load_image():
        nonlocal session_entry
        if session_entry is not None:
            return session_entry.image_bytes
        cleaned, meta = decode_image(file, for_inference=True)
        session_entry = store.store(
            elder_id=elder_id,
            actor_id=user.id,
            image_bytes=cleaned,
            metadata={**meta, "filename": (file.filename or "photo.jpg")[:120]},
            conversation_id=conversation_id,
        )
        return cleaned

    return visual_turn(
        elder_id,
        request,
        db,
        user,
        question,
        load_image,
        conversation_id=conversation_id,
        speech=spoken,
        session_image_getter=lambda: session_entry,
    )


@router.post("/companion-media/photos/{photo_id}/observe")
def observe_photo(elder_id: str, photo_id: str, body: PhotoQuestion, request: Request, response: Response, db: DB, user: Actor,
                  conversation_id: Annotated[str | None, Query(max_length=36)] = None):
    response.headers["Cache-Control"] = "no-store"
    self_access(db, user, elder_id)
    photo = scoped(db, FamilyPhoto, elder_id, photo_id)
    visibility(photo, user)
    revision = photo.updated_at

    def load():
        binary = db.get(PhotoObject, photo_id)
        if binary is None:
            raise missing()
        return clean_image(binary.payload, for_inference=True)[0]

    def recheck():
        current = scoped(db, FamilyPhoto, elder_id, photo_id)
        visibility(current, user)
        if current.updated_at != revision:
            raise Problem(409, "photo_changed", "这张照片已更新，请重新打开后再问。")

    result = visual_turn(elder_id, request, db, user, body.text, load, recheck_photo=recheck, photo_id=photo_id,
                         conversation_id=conversation_id, speech=body.speech)
    return {**result, "photo_version": revision.isoformat(timespec="microseconds")}


def visual_turn(elder_id, request, db, user, question, load, *, recheck_photo=None, photo_id=None, conversation_id=None,
                speech=None, session_image_getter=None):
    started = perf_counter()
    req_id = getattr(request.state, "request_id", "image")
    self_access(db, user, elder_id)
    if conversation_id:
        conversation_access(db, user, elder_id, conversation_id)
    rate_limit(request, "companion_image", 20)
    actor_id, sid = user.id, request.state.sid
    source_kind = "family_photo" if photo_id else "image_file"
    asr = None
    expires_at = None
    if speech:
        if not conversation_id or not question.strip() or len(question.strip()) > 300:
            raise Problem(422, "photo_speech_scope", "请在当前对话核对不超过 300 字的转写，再发送图片问题。")
        expires_at = consume(request.app.state.cache, (actor_id, sid, elder_id, conversation_id), speech)
        asr = {"source": "server", "confirmation_origin": "client_confirmation",
               **speech.model_dump(exclude={"token"})}
    interaction = TurnInput(req_id, sid, actor_id, elder_id, question,
                            conversation_id=conversation_id, modality="image_speech" if asr else "image_text",
                            image_source=source_kind, asr=asr)
    is_memory_cue = bool(MEMORY_SHARE_CUE.search(question))

    def describe():
        if any(word in question.casefold() for word in ("诊断", "是否生病", "健康状态", "有没有病", "是谁", "认出", "认不认得", "叫什么", "是我女儿", "什么关系", "identify", "who is", "diagnose")):
            return {"status": "unsupported", "answer": "照片可以用来聊画面。健康疑问请联系家人或医生，人物身份请以家人确认的信息为准。"}
        provider = getattr(request.app.state, "p7_vision_provider", None)
        if not provider:
            return {"status": "unavailable", "answer": "视觉模型（SmolVLM）当前未启用，您可以继续看这张照片，或用文字聊聊。",
                    "error_reason": "vision_not_configured"}
        content = load()
        session_entry = session_image_getter() if session_image_getter else None
        db.rollback()

        companion_model = getattr(request.app.state, "companion_model", None)
        llm_permitted = bool(companion_model and getattr(companion_model, "permits", None)
                             and companion_model.permits(actor_id, elder_id))
        describe_color = getattr(provider, "describe_object_color", None)
        subject = stated_object(question) if speech and describe_color else None
        observe_structured = getattr(provider, "observe_structured", None)

        vision_summary = ""
        try:
            if subject:
                observation = describe_color(content, subject)
                vision_summary = observation.description
            elif callable(observe_structured) and llm_permitted:
                structured = observe_structured(content, question)
                observation = structured["observation"]
                vision_summary = structured["summary"]
            else:
                observation = provider.describe(content, question)
                vision_summary = observation.description
        except (OSError, TimeoutError, RuntimeError, ValueError) as exc:
            err_code = f"vision_{type(exc).__name__.lower()}"
            log.warning(
                "image_turn request_id=%s elder_id=%s image_id=%s vision_status=error error_reason=%s detail=%s",
                req_id, elder_id, session_entry.image_id if session_entry else None, err_code, exc,
            )
            return {
                "status": "unavailable",
                "answer": f"视觉模型（SmolVLM）当前推理失败（{exc}），请稍后重试或换一张照片。",
                "error_reason": err_code,
            }

        if redis_call(request.app.state.cache.get, f"qihu:session:{sid}") != actor_id:
            raise unauthorized()
        self_access(db, user, elder_id)
        if recheck_photo:
            recheck_photo()

        metrics = {"vision_ms": observation.elapsed_ms} if observation.elapsed_ms is not None else {}
        details = {"model": observation.model, "vision_model": observation.model, "timing": metrics} if observation.model else {}
        if observation.reason:
            details["reason"] = observation.reason
        if vision_summary:
            details["vision_observation"] = vision_summary
        if session_entry is not None:
            details["image_id"] = session_entry.image_id

        # If Qwen3-4B is active and this isn't a strict P11 color-conflict speech check,
        # pass the real SmolVLM visual observation + multi-turn history to Qwen3-4B!
        if llm_permitted and not subject and callable(getattr(companion_model, "generate_visual_reply", None)):
            history = list(session_entry.turns) if session_entry is not None else []
            try:
                llm_out = companion_model.generate_visual_reply(
                    question,
                    vision_summary,
                    history=history,
                    memory_cue=is_memory_cue,
                    uncertain=bool(observation.uncertain or not vision_summary.strip()),
                    actor_id=actor_id,
                    elder_id=elder_id,
                )
            except TextModelUnavailable as exc:
                err_code = f"llm_{exc.reason}"
                log.warning(
                    "image_turn request_id=%s elder_id=%s image_id=%s vision_model=%s vision_status=%s vision_ms=%s "
                    "llm_status=error error_reason=%s",
                    req_id, elder_id, session_entry.image_id if session_entry else None,
                    observation.model, "uncertain" if observation.uncertain else "ok",
                    observation.elapsed_ms, err_code,
                )
                return {
                    "status": "llm_error",
                    "answer": f"照片已完成视觉观察，但语言模型（Qwen3-4B）生成回复失败（{exc.reason}），请稍后重试。",
                    "error_reason": err_code,
                    **details,
                }
            answer_text = (llm_out.answer if isinstance(llm_out.answer, str) else "").strip()
            if not answer_text:
                return {
                    "status": "llm_error",
                    "answer": "语言模型（Qwen3-4B）返回了空回复，请稍后重试。",
                    "error_reason": "llm_empty_output",
                    **details,
                }
            if is_memory_cue and not any(k in answer_text for k in ("分享", "记下来", "记录", "保存", "珍藏")):
                answer_text += " 如果您愿意，也可以告诉我是否想把这段珍贵的回忆分享或记下来，只有在您确认后我才会保存。"
            metrics["llm_ms"] = llm_out.latency_ms
            details["timing"] = metrics
            details["llm_model"] = llm_out.model
            details["model"] = f"{observation.model}+{llm_out.model}" if observation.model else llm_out.model
            details["memory_suggestion"] = is_memory_cue
            details["memory_saved"] = False
            if session_entry is not None:
                get_image_session_store(request.app).append_turn(
                    session_entry.image_id,
                    elder_id=elder_id,
                    user_question=question,
                    assistant_answer=answer_text[:400],
                )
            turn_status = "uncertain" if observation.uncertain else (
                "observed" if observation.model and getattr(provider, "mode", None) == "local_model" else "test_provider"
            )
            log.info(
                "image_turn request_id=%s elder_id=%s image_id=%s vision_model=%s vision_status=%s vision_ms=%s "
                "llm_model=%s llm_status=ok llm_ms=%s memory_cue=%s",
                req_id, elder_id, session_entry.image_id if session_entry else None,
                observation.model, turn_status, observation.elapsed_ms, llm_out.model, llm_out.latency_ms, is_memory_cue,
            )
            return {
                "status": turn_status,
                "answer": answer_text[:400],
                "source": "family_photo" if recheck_photo else "image_file",
                "generated": True,
                **details,
            }

        if observation.uncertain or not observation.description.strip():
            return {"status": "uncertain", "answer": "这张照片有些细节看不清。您可以说说想聊的地方。", **details}
        status = "observed" if observation.model and getattr(provider, "mode", None) == "local_model" else "test_provider"
        if session_entry is not None:
            get_image_session_store(request.app).append_turn(
                session_entry.image_id,
                elder_id=elder_id,
                user_question=question,
                assistant_answer=observation.description[:300],
            )
        return {"status": status, "answer": observation.description[:300],
                "source": "family_photo" if recheck_photo else "image_file", "generated": True,
                **({"memory_suggestion": True, "memory_saved": False} if is_memory_cue else {}), **details}

    def out_of_scope(*_):
        raise RuntimeError("Photo questions cannot call text or memory tools")

    original = speech.original if speech and speech.language == CANTONESE else ""
    result = run_graph({"input": interaction, "question": question, "previous": "", "image_turn": True,
                        "dialect_original": original},
                       Tools(out_of_scope, out_of_scope, out_of_scope, out_of_scope, Event(), describe_image=describe),
                       req_id)
    source = result.get("source", "image_question" if len(result["agent_trace"]["steps"]) > 1 else "safety")
    timing = {**result.get("timing", {}), "total_ms": elapsed_ms(started)}
    if speech:
        result["fusion"] = {"status": "not_processed" if source == "safety" else "not_comparable"}
    if source != "safety":
        if redis_call(request.app.state.cache.get, f"qihu:session:{sid}") != actor_id:
            raise unauthorized()
        elder_access(db, user, elder_id, write=True, self_write=True, serialize=True)
        if conversation_id:
            conversation_access(db, user, elder_id, conversation_id)
        if recheck_photo:
            recheck_photo()
        if expires_at is not None and expires_at <= time() and result["status"] != "needs_clinician":
            raise Problem(409, "photo_speech_expired", "转写在处理期间已失效。请重新说一次，或改用打字。")
        vision_state = "unavailable" if result["status"] == "llm_error" else result["status"]
        result["vision"] = {"status": vision_state, "source": source_kind,
                            "observation": result.get("vision_observation") or (
                                result["answer"] if result["status"] in {"observed", "test_provider"} else None
                            ),
                            "model": result.get("vision_model") or result.get("model"),
                            "reason": result.get("reason") or result.get("error_reason")}
        vision_use = "observation"
        if speech and result["status"] == "observed":
            fusion = compare_colors(question, result["answer"])
            result["fusion"]["status"] = fusion
            if fusion == "consistent":
                vision_use = "consistent"
            if fusion == "conflict":
                vision_use = "comparison"
                result["status"] = "needs_confirmation"
                result["answer"] = "您描述的颜色与照片中的颜色判断不一致，我还不能确定。请核对一下转写，或换一张更清楚的照片。"
                result["vision"]["observation"] = None
        if result["status"] != "needs_clinician":
            vision_status = result["vision"]["status"]
            task_status = {"observed": "direct_answer", "test_provider": "test_output",
                           "unavailable": "fallback", "llm_error": "fallback"}.get(vision_status, "needs_clarification")
            if result["status"] == "needs_confirmation":
                task_status = "needs_clarification"
            task = task_record("companion", question, task_status, "not_needed")
            result["subquestions"] = [task]
            if vision_status == "observed":
                result["_vision_task_uses"] = {task["id"]: vision_use}
        if photo_id and result["status"] in {"observed", "test_provider", "uncertain", "unavailable"}:
            began = perf_counter()
            facts = visible_photo_facts(db, user, elder_id, photo_id)
            result["agent_trace"]["steps"].append({"agent": "memory", "tool": "authorized_photo_links",
                                                   "status": "ok" if facts else "insufficient",
                                                   "elapsed_ms": elapsed_ms(began), "evidence_count": len(facts)})
            if facts:
                result["answer"] += "\n\n与这张照片关联的已确认回忆：\n" + "\n".join(fact["content"] for fact in facts)
                result["evidence"] = [{"kind": "personal", **fact} for fact in facts]
            result["subquestions"].append(task_record("memory", question, "direct_answer" if facts else "insufficient_evidence",
                                                      "complete", [fact["id"] for fact in facts]))
    timing["total_ms"] = elapsed_ms(started)
    result["context"] = interaction.public(result, timing)
    if result.get("status") == "needs_clinician":
        record_safety_triage_event(db, elder_id, actor_id, "image", request.state.request_id)
    session_trace.record(request, db, actor_id, elder_id, conversation_id, result)
    payload = {
        "status": result["status"],
        "answer": result["answer"],
        "source": source,
        "model": result.get("model"),
        "timing": timing,
        "context": result["context"],
        "request_id": req_id,
    }
    for optional_key in (
        "reason", "error_reason", "image_id", "vision_model", "llm_model",
        "vision_observation", "memory_suggestion", "memory_saved",
    ):
        if result.get(optional_key) is not None:
            payload[optional_key] = result[optional_key]
    return payload


@router.post("/companion-media/photos/{photo_id}/question")
def confirmed_photo_story(elder_id: str, photo_id: str, body: Note, request: Request, response: Response, db: DB, user: Actor):
    response.headers["Cache-Control"] = "no-store"
    self_access(db, user, elder_id)
    photo = scoped(db, FamilyPhoto, elder_id, photo_id)
    visibility(photo, user)
    if gate := safety({"question": body.text, "previous": ""}).get("reply"):
        return {"status": gate["status"], "answer": gate["answer"], "source": "safety"}
    if redis_call(request.app.state.cache.get, f"qihu:session:{request.state.sid}") != user.id:
        raise unauthorized()
    # The elder row lock serializes this read with photo edits, fact edits and share changes.
    db.refresh(photo)
    visibility(photo, user)
    facts = visible_photo_facts(db, user, elder_id, photo.id)
    return {"status": "confirmed" if facts else "insufficient", "source": "confirmed_memory",
            "photo_version": photo.updated_at.isoformat(), "facts": facts,
            "answer": "\n".join(fact["content"] for fact in facts) or "这张照片还没有关联的已确认回忆。"}


def visible_photo_facts(db, user, elder_id, photo_id):
    rows = db.execute(
        select(MemoryFact.id, MemoryFact.revision, MemoryFact.category, MemoryFact.title, MemoryFact.content)
        .join(PhotoMemoryLink, PhotoMemoryLink.fact_id == MemoryFact.id)
        .where(PhotoMemoryLink.photo_id == photo_id, MemoryFact.elder_id == elder_id,
               MemoryFact.status == "confirmed", MemoryFact.confirmed_at.is_not(None), fact_scope(user),
               MemoryFact.category.in_(("家庭故事", "家庭成员", "家庭信息")))
        .order_by(MemoryFact.category, MemoryFact.id)
        .with_for_update()
    )
    return [dict(row._mapping) for row in rows if not SENSITIVE.search(row.title + row.content)]


@router.put("/voice-consents/{consent_id}/voice-id", status_code=204)
def enroll_voice(elder_id: str, consent_id: str, body: VoiceEnrollment, request: Request, db: DB, user: Actor):
    elder = elder_access(db, user, elder_id, serialize=True)
    item = scoped(db, VoiceConsent, elder_id, consent_id)
    db.refresh(item, with_for_update=True)
    if user.role != "family" or item.speaker_id != user.id:
        raise forbidden("只有声音本人可以登记已获授权的音色。")
    if item.status != "pending" or item.expires_on < local_day():
        raise Problem(409, "voice_consent_inactive", "声音授权已失效，请重新申请。")
    provider = getattr(request.app.state, "p7_voice_provider", None)
    if not provider or not available_speaker(db, elder_id, user.id) or not provider.accepts(user.id, body.voice_id):
        raise Problem(503, "voice_unavailable", "暂时无法验证此音色。可以继续使用普通朗读。")
    bindings = {**elder.settings.get("authorized_voice_ids", {}), item.id: body.voice_id}
    elder.settings = {**elder.settings, "authorized_voice_ids": bindings}
    item.status = "granted"
    item.granted_at = now()
    audit(db, user, elder_id, "voice.enroll", item.id)
    db.commit()


@router.post("/voice-consents/{consent_id}/preview")
async def preview_voice(elder_id: str, consent_id: str, request: Request, db: DB, user: Actor):
    provider = getattr(request.app.state, "p7_voice_provider", None)
    if callable(getattr(provider, "preview_async", None)):
        return await async_voice_preview(elder_id, consent_id, request, db, user)
    return await run_in_threadpool(prepare_voice_preview, elder_id, consent_id, request, db, user)


def authorize_preview(elder_id, consent_id, request, db, user):
    elder = elder_access(db, user, elder_id)
    rate_limit(request, "voice_preview", 8)
    item = scoped(db, VoiceConsent, elder_id, consent_id)
    if user.role != "elder" and item.speaker_id != user.id:
        raise forbidden()
    voice_id = elder.settings.get("authorized_voice_ids", {}).get(item.id)
    if (item.status != "granted" or item.revoked_at or item.expires_on < local_day()
            or not available_speaker(db, elder_id, item.speaker_id) or not voice_id):
        raise forbidden("这条声音授权当前不可用。")
    provider = getattr(request.app.state, "p7_voice_provider", None)
    if not provider or not provider.accepts(item.speaker_id, voice_id):
        raise Problem(503, "voice_unavailable", "亲情音色暂不可用，可使用普通朗读。")
    db.rollback()
    return provider, voice_id


def prepare_voice_preview(elder_id, consent_id, request, db, user):
    provider, voice_id = authorize_preview(elder_id, consent_id, request, db, user)
    try:
        sample = provider.preview(voice_id, AI_PREVIEW)
    except (OSError, TimeoutError) as exc:
        raise Problem(503, "voice_unavailable", "亲情音色暂不可用，可使用普通朗读。") from exc
    return deliver_voice_preview(elder_id, consent_id, request, db, user, sample)


async def async_voice_preview(elder_id, consent_id, request, db, user):
    provider, voice_id = await run_in_threadpool(authorize_preview, elder_id, consent_id, request, db, user)

    async def disconnected():
        while (await request.receive())["type"] != "http.disconnect":
            pass

    job = create_task(provider.preview_async(voice_id, AI_PREVIEW))
    watcher = create_task(disconnected())
    try:
        async with timeout(15):
            done, _ = await wait({job, watcher}, return_when=FIRST_COMPLETED)
            if watcher in done:
                return Response(status_code=499)
            sample = job.result()
    except (OSError, TimeoutError) as exc:
        raise Problem(503, "voice_unavailable", "亲情音色暂不可用，可使用普通朗读。") from exc
    finally:
        job.cancel()
        watcher.cancel()
        with suppress(CancelledError, OSError, TimeoutError):
            await job
        with suppress(CancelledError):
            await watcher
    return await run_in_threadpool(deliver_voice_preview, elder_id, consent_id, request, db, user, sample)


def deliver_voice_preview(elder_id, consent_id, request, db, user, sample):
    if redis_call(request.app.state.cache.get, f"qihu:session:{request.state.sid}") != user.id:
        raise unauthorized()
    elder_access(db, user, elder_id, serialize=True)
    item = scoped(db, VoiceConsent, elder_id, consent_id)
    db.refresh(item, with_for_update=True)
    if (item.status != "granted" or item.revoked_at or item.expires_on < local_day()
            or not available_speaker(db, elder_id, item.speaker_id)):
        raise forbidden("声音授权已变更。")
    try:
        if len(sample.wav) > IMAGE_LIMIT:
            raise ValueError("preview too large")
        with open_wave(BytesIO(sample.wav), "rb") as wav:
            if not 0 < wav.getnframes() <= wav.getframerate() * 15 or not wav.readframes(1):
                raise ValueError("invalid preview length")
    except (WaveError, EOFError, ValueError) as exc:
        raise Problem(503, "voice_unavailable", "音频暂时无法播放。") from exc
    audit(db, user, elder_id, "voice.preview", item.id)
    db.commit()
    return Response(sample.wav, media_type="audio/wav", headers={"Cache-Control": "no-store", "X-Voice-Type": "ai-synthesis"})


def available_speaker(db, elder_id, speaker_id):
    return speaker_id and db.scalar(select(FamilyRelation.id).where(
        FamilyRelation.elder_id == elder_id, FamilyRelation.user_id == speaker_id,
        FamilyRelation.revoked_at.is_(None), FamilyRelation.permission.in_(("owner", "manager", "viewer")),
    ))
