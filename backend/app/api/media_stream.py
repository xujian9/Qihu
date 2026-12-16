"""Authenticated browser-to-server speech transport; never writes audio to a file."""

import asyncio
import json
import re
from base64 import b64encode
from time import perf_counter
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, WebSocket
from fastapi.responses import StreamingResponse
from pydantic import StringConstraints
from starlette.websockets import WebSocketDisconnect

from app.agents.care_graph import safety
from app.api.memory import conversation_access, self_access
from app.core.errors import Problem
from app.dependencies.security import COOKIE, DB, Actor, principal, rate_limit, redis_call
from app.repositories.ownership import elder_access
from app.schemas.contracts import Input
from app.services.companion_preferences import VoiceProfile, settings_for
from app.services.dialect_asr import CANTONESE, transcript_warning
from app.services.dialect_metrics import record_result
from app.services.dialect_text import NORMALIZER, normalize_cantonese
from app.services.photo_speech import issue

NO_CACHE = {"X-Accel-Buffering": "no", "Cache-Control": "no-store"}

router = APIRouter(prefix="/elders/{elder_id}/companion-media", tags=["陪伴音频流"])
SEGMENTS = re.compile(r"[^。！？；\n]{1,100}[。！？；]?|[。！？；]")
FIRST_CLAUSE = re.compile(r"^(.{4,24}?[，,、：:。！？；\n])(.*)$")


def split_speech_segments(text: str) -> list[str]:
    """Split text by sentence punctuation so each complete sentence plays smoothly without mid-sentence pauses."""
    return [part.strip() for part in SEGMENTS.findall(text) if part.strip()]


class ReadAloud(Input):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    language: Literal["zh-CN", "zh-HK", "en-US"] = "zh-CN"
    slow: bool = False
    voice_profile: VoiceProfile | None = None


@router.get("/speech-capabilities")
async def speech_capabilities(elder_id: str, request: Request, db: DB, user: Actor):
    elder_access(db, user, elder_id)
    provider = getattr(request.app.state, "local_speech", None)
    if provider is None or not provider.ready():
        return {
            "engine": "browser",
            "breeze_available": False,
            "fallback_available": False,
            "sample_rate": 24000,
            "saved_voices": [],
            "profiles": [],
            "supported_languages": ["zh-CN"],
            "cantonese_supported": False,
            "voice_blending_supported": False,
            "native_speed_control": False,
            "speed_mechanism": "browser_speech_synthesis",
        }
    cap_fn = getattr(provider, "capabilities", None)
    if callable(cap_fn):
        return await cap_fn()
    return {
        "engine": "windows-sapi-fallback",
        "breeze_available": False,
        "fallback_available": True,
        "sample_rate": 24000,
        "saved_voices": [],
        "profiles": [],
        "supported_languages": ["zh-CN", "en-US"],
        "cantonese_supported": False,
        "voice_blending_supported": False,
        "native_speed_control": True,
        "speed_mechanism": "windows_sapi_rate",
    }


def frame(**data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


@router.post("/speech-stream")
def speech_stream(elder_id: str, body: ReadAloud, request: Request, db: DB, user: Actor):
    self_access(db, user, elder_id)
    elder_row = elder_access(db, user, elder_id)
    rate_limit(request, "speech_stream", 20)
    provider = getattr(request.app.state, "local_speech", None)
    if not provider or not provider.ready():
        raise Problem(503, "speech_unavailable", "服务端普通朗读暂不可用，可使用设备朗读。")
    saved_prefs = settings_for(elder_row).preferences
    effective_profile = body.voice_profile or saved_prefs.voice_profile
    segments = split_speech_segments(body.text)
    actor_id, sid = user.id, request.state.sid
    db.rollback()

    async def output():
        started = perf_counter()
        seq = 0
        try:
            async with asyncio.timeout(45):
                stream_fn = getattr(provider, "synthesize_stream", None)
                if callable(stream_fn):
                    if redis_call(request.app.state.cache.get, f"qihu:session:{sid}") != actor_id:
                        yield frame(type="error", code="session_changed")
                        return
                    async for audio in stream_fn(body.text, body.language, body.slow):
                        if redis_call(request.app.state.cache.get, f"qihu:session:{sid}") != actor_id:
                            yield frame(type="error", code="session_changed")
                            return
                        yield frame(type="audio", seq=seq, text=body.text if seq == 0 else "",
                                    wav=b64encode(audio).decode(),
                                    engine=getattr(provider, "last_engine", "local_stream"),
                                    voice_profile=effective_profile,
                                    elapsed_ms=round((perf_counter() - started) * 1000))
                        seq += 1
                else:
                    for segment in segments:
                        if redis_call(request.app.state.cache.get, f"qihu:session:{sid}") != actor_id:
                            yield frame(type="error", code="session_changed")
                            return
                        try:
                            audio = await provider.synthesize(segment, body.language, body.slow, voice_profile=effective_profile)
                        except TypeError:
                            audio = await provider.synthesize(segment, body.language, body.slow)
                        if redis_call(request.app.state.cache.get, f"qihu:session:{sid}") != actor_id:
                            yield frame(type="error", code="session_changed")
                            return
                        yield frame(type="audio", seq=seq, text=segment, wav=b64encode(audio).decode(),
                                    engine=getattr(provider, "last_engine", "local_stream"),
                                    voice_profile=effective_profile,
                                    elapsed_ms=round((perf_counter() - started) * 1000))
                        seq += 1
            yield frame(type="end")
        except (Problem, OSError, ValueError, TimeoutError):
            yield frame(type="error", code="speech_unavailable")

    return StreamingResponse(output(), media_type="application/x-ndjson", headers=NO_CACHE)


@router.websocket("/asr-stream")
async def asr_stream(websocket: WebSocket, elder_id: str, language: Literal["zh-CN", "zh-HK", "en-US"] = "zh-CN",
                     photo_conversation_id: Annotated[str | None, Query(max_length=36)] = None):
    provider = getattr(websocket.app.state, "stream_asr", None)
    if (websocket.headers.get("origin") not in websocket.app.state.settings.cors_origins or not provider
            or language not in getattr(provider, "languages", ("zh-CN", "zh-HK", "en-US"))):
        await websocket.close(code=1008)
        return
    try:
        with websocket.app.state.sessions() as db:
            user = principal(websocket, db, websocket.cookies.get(COOKIE))
            if user.role != "elder":
                await websocket.close(code=1008)
                return
            elder_access(db, user, elder_id)
            if photo_conversation_id is not None:
                conversation_access(db, user, elder_id, photo_conversation_id)
            rate_limit(websocket, "stream_asr", 12)
            user_id, sid = user.id, websocket.state.sid
    except Problem:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    started = perf_counter()

    def receipt(text):
        if photo_conversation_id is None:
            return {}
        with websocket.app.state.sessions() as db:
            self_access(db, user, elder_id)
            conversation_access(db, user, elder_id, photo_conversation_id)
        return issue(websocket.app.state.cache, (user_id, sid, elder_id, photo_conversation_id), text, language)

    try:
        async with asyncio.timeout(35), provider.open(language) as recognizer:
            previous = ""
            byte_count = 0
            await websocket.send_json({"type": "ready"})
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    return
                if redis_call(websocket.app.state.cache.get, f"qihu:session:{sid}") != user_id:
                    await websocket.close(code=1008)
                    return
                if message.get("text") == "end":
                    finish_started = perf_counter()
                    final = (await recognizer.finish()).strip()[:300]
                    if redis_call(websocket.app.state.cache.get, f"qihu:session:{sid}") != user_id:
                        await websocket.close(code=1008)
                        return
                    details = {}
                    if language == CANTONESE:
                        normalized = normalize_cantonese(final)
                        details = {"normalized": normalized, "normalizer": NORMALIZER, "needs_confirmation": True}
                        capture = getattr(recognizer, "capture", {})
                        reason = transcript_warning(final, capture)
                        details["needs_clarification"] = reason is not None
                        details["transcript_status"] = "uncertain" if reason else "unverified"
                        details["transcript_warning"] = reason
                        if capture:
                            details["capture"] = capture
                        if final:
                            guided = safety({"question": normalized, "previous": "", "dialect_original": final}).get("reply")
                            if guided and guided["status"] in {"needs_clinician", "clarify_symptoms", "contact_family"}:
                                details["safety_notice"] = guided["answer"]
                                details["safety_level"] = guided["status"]
                    if language == CANTONESE:
                        record_result(websocket.app.state.cache, elder_id, "recognized" if final else "empty")
                    await websocket.send_json({"type": "final", "text": final, **details, **receipt(final),
                                               "finalize_ms": round((perf_counter() - finish_started) * 1000),
                                               "elapsed_ms": round((perf_counter() - started) * 1000)})
                    break
                pcm = message.get("bytes") or b""
                byte_count += len(pcm)
                if not pcm or len(pcm) > 6400 or len(pcm) % 2 or byte_count > 960000:
                    await websocket.close(code=1003)
                    return
                partial = (await recognizer.feed(pcm)).strip()[:300]
                if redis_call(websocket.app.state.cache.get, f"qihu:session:{sid}") != user_id:
                    await websocket.close(code=1008)
                    return
                if final := getattr(recognizer, "endpoint_text", ""):
                    await websocket.send_json({"type": "final", "text": final[:300], "endpoint": "silence", **receipt(final),
                                               "elapsed_ms": round((perf_counter() - started) * 1000)})
                    break
                if partial != previous:
                    previous = partial
                    await websocket.send_json({"type": "partial", "text": partial})
        await websocket.close()
    except WebSocketDisconnect:
        return
    except (Problem, OSError, TimeoutError):
        if language == CANTONESE:
            record_result(websocket.app.state.cache, elder_id, "unavailable")
        try:
            await websocket.close(code=1011)
        except (WebSocketDisconnect, RuntimeError):
            pass
