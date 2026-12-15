import logging
from asyncio import CancelledError, create_task, sleep
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from anyio import to_thread
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware

from app.agents.contracts import CompanionTextProvider
from app.api import (
    auth,
    care,
    care_notifications,
    care_planning,
    companion,
    elders,
    experience,
    knowledge,
    media_stream,
    memory,
    photos,
    resources,
    workspace,
)
from app.core.config import Settings, get_settings
from app.core.db import make_engine, session_factory
from app.core.errors import Problem
from app.dependencies.security import Actor
from app.models.entities import PersonalMemoryIndex
from app.services.anima_index import AnimaIndex
from app.services.care_notifications import run_notice_cycle
from app.services.companion_text import OpenAICompatibleText
from app.services.episodes import run_pending
from app.services.intent_shadow import IntentProvider, IntentShadow
from app.services.personal_memory import sync
from app.services.web_push import WebPush

log = logging.getLogger("uvicorn.error")
API = "/api/v1"
MAX_BODY = 9 * 1024 * 1024


class LimitBody:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        byte_count = 0

        async def limited():
            nonlocal byte_count
            message = await receive()
            byte_count += len(message.get("body", b""))
            if byte_count > MAX_BODY:
                raise HTTPException(413)
            return message

        async def connected_send(message):
            disconnected = scope.get("state", {}).get("turn_disconnected")
            if disconnected is None or not disconnected.is_set():
                await send(message)

        await self.app(scope, limited, connected_send)


def error(status: int, code: str, message: str, request: Request, **extra):
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "request_id": getattr(request.state, "request_id", None),
                **extra,
            }
        },
        status_code=status,
    )


def create_app(settings: Settings | None = None, *, cache=None, companion_model: CompanionTextProvider | None = None,
               intent_provider: IntentProvider | None = None, managed_shadow=None):
    settings = settings or get_settings()
    engine = make_engine(settings)
    sessions = session_factory(engine)
    anima_index = AnimaIndex(settings.personal_memory_dir)
    shadow = managed_shadow or (
        IntentShadow(intent_provider, confidence=settings.intent_shadow_min_confidence,
                     timeout=settings.intent_shadow_timeout_seconds)
        if intent_provider is not None and settings.intent_shadow_enabled and settings.intent_shadow_actor_ids
        else None
    )
    redis = (
        cache
        if cache is not None
        else Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2, socket_connect_timeout=2)
    )

    def retry_indexes():
        try:
            with sessions() as db:
                pending = list(db.scalars(select(PersonalMemoryIndex.elder_id).where(PersonalMemoryIndex.dirty).limit(25)))
            for elder_id in pending:
                with sessions() as db:
                    sync(db, anima_index, elder_id)
        except SQLAlchemyError as exc:
            log.warning("personal memory retry unavailable type=%s", type(exc).__name__)

    async def retry_job():
        while True:
            await sleep(5)
            try:
                await to_thread.run_sync(run_pending, sessions)
            except SQLAlchemyError as exc:
                log.warning("episode queue unavailable type=%s", type(exc).__name__)
            await to_thread.run_sync(retry_indexes)

    async def reminder_job(state):
        while True:
            try:
                await to_thread.run_sync(run_notice_cycle, sessions, state.care_push)
            except SQLAlchemyError as exc:
                log.warning("care reminder queue unavailable type=%s", type(exc).__name__)
            await sleep(8)

    @asynccontextmanager
    async def lifespan(_app):
        if getattr(_app.state, "preload_public_rag", False):
            began = perf_counter()
            try:
                stages = await to_thread.run_sync(knowledge.preload_public_indexes, _app)
                log.info("public rag preload elapsed_ms=%.2f stages=%s", (perf_counter() - began) * 1000, stages)
            except (Problem, OSError, ValueError, TimeoutError):
                log.warning("public rag preload unavailable; first query will retry")
        worker = create_task(retry_job())
        reminders = create_task(reminder_job(_app.state))
        try:
            if managed_shadow:
                managed_shadow.start()
            yield
        finally:
            worker.cancel()
            reminders.cancel()
            with suppress(CancelledError):
                await worker
            with suppress(CancelledError):
                await reminders
            if shadow:
                shadow.close()
            video = getattr(_app.state, "p7_video_provider", None)
            if callable(getattr(video, "shutdown", None)):
                await video.shutdown()
            engine.dispose()
            redis.close()

    app = FastAPI(
        title="栖护 P1 照护业务 API",
        version="1.0.0",
        lifespan=lifespan,
        description="结构化居家照护数据、家庭权限与本机开发联调。",
    )
    app.state.settings = settings
    app.state.cache = redis
    app.state.engine = engine
    app.state.sessions = sessions
    app.state.anima_index = anima_index
    app.state.intent_shadow = shadow

    @app.get(API + "/system/local-model", tags=["系统"])
    def local_model_status(actor: Actor):
        if actor.role != "admin":
            raise Problem(403, "forbidden", "仅管理员可查看本机模型状态。")
        return managed_shadow.status() if managed_shadow else {"state": "disabled", "backend": None}

    app.state.care_push = None
    if settings.care_push_key:
        try:
            app.state.care_push = WebPush(settings.care_push_key, settings.care_push_subject,
                                          trust_env=settings.care_push_use_system_proxy)
        except (ImportError, OSError, ValueError) as exc:
            log.warning("care push setup unavailable type=%s", type(exc).__name__)
    app.state.companion_model = companion_model if companion_model is not None else OpenAICompatibleText(settings, cache=redis)
    if settings.vidu_video_enabled:
        from app.services.vidu_video import ViduVideo

        app.state.p7_video_provider = ViduVideo(app.state)
    if settings.breeze_tts_url or settings.local_speech_enabled or settings.local_speech_script:
        from app.services.local_speech import BreezeSpeech, WindowsSpeech

        fallback_speech = None
        if settings.local_speech_enabled or settings.local_speech_script:
            speech_script = settings.local_speech_script or (Path(__file__).resolve().parents[2] / "scripts/local-test/speech.ps1")
            try:
                candidate = WindowsSpeech(speech_script)
                if candidate.ready():
                    fallback_speech = candidate
            except (ImportError, OSError, ValueError) as exc:
                log.warning("local speech setup unavailable type=%s", type(exc).__name__)
        if settings.breeze_tts_url:
            breeze = BreezeSpeech(
                settings.breeze_tts_url,
                voice_id=settings.breeze_tts_voice_id,
                instruction=settings.breeze_tts_instruction,
                timeout_seconds=settings.breeze_tts_timeout_seconds,
                fallback=fallback_speech,
            )
            if breeze.ready():
                app.state.local_speech = breeze
        elif fallback_speech is not None:
            app.state.local_speech = fallback_speech
    if settings.local_asr_mandarin_dir or settings.local_asr_cantonese_dir:
        asr_providers = []
        if settings.local_asr_mandarin_dir and (settings.local_asr_mandarin_dir / "am/final.mdl").is_file():
            try:
                from app.services.local_asr import MandarinASR

                asr_providers.append(MandarinASR(settings.local_asr_mandarin_dir))
            except Exception as exc:  # noqa: BLE001 - Vosk raises bare Exception on invalid native files.
                log.warning("local mandarin asr unavailable type=%s", type(exc).__name__)
        if settings.local_asr_cantonese_dir and (settings.local_asr_cantonese_dir / "model.int8.onnx").is_file():
            try:
                from app.services.dialect_asr import CantoneseASR

                asr_providers.append(CantoneseASR(settings.local_asr_cantonese_dir))
            except (ImportError, OSError, ValueError, RuntimeError) as exc:
                log.warning("local cantonese asr unavailable type=%s", type(exc).__name__)
        if len(asr_providers) == 1:
            app.state.stream_asr = asr_providers[0]
        elif len(asr_providers) > 1:
            from app.services.dialect_asr import SpeechRouter

            app.state.stream_asr = SpeechRouter(*asr_providers)
    if settings.local_vision_url:
        from app.services.local_vision import LocalVision

        try:
            app.state.p7_vision_provider = LocalVision(origin=settings.local_vision_url)
        except (ImportError, OSError, ValueError) as exc:
            log.warning("local vision setup unavailable type=%s", type(exc).__name__)

    @app.middleware("http")
    async def request_policy(request: Request, call_next):
        started = perf_counter()
        request.state.request_id = uuid4().hex
        origin = request.headers.get("origin")
        size = request.headers.get("content-length", "0")
        try:
            if size.isdecimal() and int(size) > MAX_BODY:
                response = error(413, "body_too_large", "请求体过大。", request)
            elif (
                request.method not in {"GET", "HEAD", "OPTIONS"}
                and origin
                and origin not in settings.cors_origins
                and origin != str(request.base_url).rstrip("/")
            ):
                response = error(403, "invalid_origin", "该请求来源未获授权。", request)
            else:
                response = await call_next(request)
        except Exception as exc:
            log.error("request failure id=%s stage=%s type=%s", request.state.request_id,
                      getattr(request.state, "turn_stage", "request"), type(exc).__name__)
            response = error(500, "internal_error", "服务暂不可用，请稍后重试。", request)
        response.headers["X-Request-Id"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith(API):
            response.headers.setdefault("Cache-Control", "private, no-store")
        route = request.scope.get("route")
        log.info(
            "request id=%s method=%s route=%s status=%s total_ms=%.1f",
            request.state.request_id,
            request.method,
            getattr(route, "path", "<unmatched>"),
            response.status_code,
            (perf_counter() - started) * 1000,
        )
        return response

    app.add_middleware(LimitBody)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Request-Id"],
    )

    @app.exception_handler(Problem)
    async def problem(request, exc):
        return error(exc.status, exc.code, exc.message, request)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        fields = [{"field": ".".join(map(str, item["loc"])), "type": item["type"]} for item in exc.errors()]
        return error(422, "validation_error", "提交内容不符合接口要求。", request, fields=fields)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error(exc.status_code, f"http_{exc.status_code}", "请求无法完成。", request)

    @app.get(API + "/health/live", tags=["健康检查"])
    def live():
        return {"status": "ok"}

    @app.get(API + "/health/ready", tags=["健康检查"])
    def ready():
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT version_num FROM alembic_version"))
            redis.ping()
        except (SQLAlchemyError, RedisError) as exc:
            raise Problem(503, "dependencies_unavailable", "数据库迁移或会话服务尚未就绪。") from exc
        return {"status": "ok", "database": engine.dialect.name, "redis": "ok"}

    for router in (
        auth.router,
        elders.router,
        care.router,
        care_planning.router,
        care_notifications.router,
        memory.router,
        companion.router,
        experience.router,
        media_stream.router,
        knowledge.router,
        photos.router,
        resources.router,
        workspace.router,
    ):
        app.include_router(router, prefix=API)
    return app
