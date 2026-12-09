"""Authenticated short-lived video delivery handles, with no implicit provider."""

import logging
from secrets import token_urlsafe
from time import perf_counter

from app.core.errors import Problem
from app.dependencies.security import principal, redis_call
from app.repositories.ownership import elder_access

VIDEO_TTL = 600
log = logging.getLogger("uvicorn.error")


def is_live(provider):
    return bool(provider and getattr(provider, "mode", None) == "live"
                and (is_managed(provider) or (callable(getattr(provider, "open", None))
                     and (is_rtc(provider) or callable(getattr(provider, "playback", None))))))


def is_rtc(provider):
    return callable(getattr(provider, "answer_offer", None))


def is_managed(provider):
    return bool(provider and getattr(provider, "managed_rtc", False))


def available(provider, elder_id):
    return bool(provider and provider.ready() and (not is_managed(provider) or provider.permits(elder_id)))


def verify(request, token, actor_id, elder_id, session_id):
    with request.app.state.sessions() as db:
        try:
            user = principal(request, db, token)
            if user.id != actor_id or user.role != "elder":
                return False
            elder_access(db, user, elder_id)
            return active(request, actor_id, elder_id, session_id)
        except Problem:
            return False


def key(request, actor_id, elder_id, session_id):
    return f"qihu:video:{request.state.sid}:{actor_id}:{elder_id}:{session_id}"


def start(request, actor_id, elder_id):
    provider = getattr(request.app.state, "p7_video_provider", None)
    if not available(provider, elder_id):
        raise Problem(503, "video_unavailable", "视频服务暂未开放，您仍可语音或打字。")
    session_id = token_urlsafe(24)
    session_key = key(request, actor_id, elder_id, session_id)
    redis_call(request.app.state.cache.set, session_key, "active", ex=VIDEO_TTL)
    if is_live(provider) and not is_managed(provider):
        started = perf_counter()
        try:
            provider.open(session_id)
        except (OSError, TimeoutError) as exc:
            close(request, actor_id, elder_id, session_id)
            raise Problem(503, "video_unavailable", "视频连接失败，您仍可继续语音或打字。") from exc
        finally:
            log.info("companion video_open_ms=%.2f", (perf_counter() - started) * 1000)
    return session_id


def active(request, actor_id, elder_id, session_id):
    return redis_call(request.app.state.cache.get, key(request, actor_id, elder_id, session_id)) == "active"


def interrupt(request, actor_id, elder_id, session_id):
    if not active(request, actor_id, elder_id, session_id):
        raise Problem(404, "video_session_missing", "视频会话已关闭。")
    provider = getattr(request.app.state, "p7_video_provider", None)
    if provider and hasattr(provider, "interrupt"):
        try:
            provider.interrupt(session_id)
        except (OSError, TimeoutError) as exc:
            close(request, actor_id, elder_id, session_id)
            raise Problem(503, "video_unavailable", "视频已关闭，可继续语音聊天。") from exc
    else:
        close(request, actor_id, elder_id, session_id)


def close(request, actor_id, elder_id, session_id):
    session_key = key(request, actor_id, elder_id, session_id)
    cache = request.app.state.cache
    if not redis_call(cache.set, session_key, "closing", xx=True, keepttl=True):
        return
    cleanup_key = session_key + ":cleanup"
    if not redis_call(cache.set, cleanup_key, "active", nx=True, ex=30):
        return
    try:
        provider = getattr(request.app.state, "p7_video_provider", None)
        if provider:
            try:
                provider.stop(session_id)
            except (OSError, TimeoutError) as exc:
                raise Problem(503, "video_cleanup_pending", "会话已关闭，服务资源需稍后清理。") from exc
        redis_call(cache.delete, session_key)
    finally:
        redis_call(cache.delete, cleanup_key)
