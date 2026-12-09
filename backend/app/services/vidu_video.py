"""Vidu audio-to-avatar adapter. Reuses Anima Brain's MIT-licensed ViduAvatar transport."""

import logging
from asyncio import CancelledError, Task, create_task, current_task, shield, sleep, timeout
from contextlib import suppress
from dataclasses import dataclass
from io import BytesIO
from time import monotonic
from types import SimpleNamespace
from urllib.parse import urlsplit
from wave import Error as WaveError
from wave import open as open_wave

import httpx
from anyio import from_thread
from companion_engine.call_providers import ViduAvatar
from companion_engine.providers import ProviderError
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from websockets.exceptions import WebSocketException

log = logging.getLogger("uvicorn.error")
PROVIDER_ERRORS = (
    OSError, TimeoutError, ProviderError, WebSocketException, httpx.HTTPError,
    ValueError, WaveError, RedisError, SQLAlchemyError, TypeError, AttributeError,
)
PCM_BYTES_PER_SECOND = 48_000


@dataclass
class Room:
    avatar: ViduAvatar
    deadline: float
    watchdog: Task | None = None
    monitor: Task | None = None
    opening: Task | None = None
    audio: Task | None = None
    interrupting: Task | None = None
    phase: str = "connecting"
    turn: int = 0
    audio_started: bool = False
    closing: bool = False
    cleanup_pending: bool = False


def wav_pcm(data: bytes) -> bytes:
    with open_wave(BytesIO(data), "rb") as source:
        if (source.getframerate(), source.getnchannels(), source.getsampwidth(), source.getcomptype()) != (
            24_000, 1, 2, "NONE"
        ):
            raise ValueError("Avatar requires 24 kHz mono PCM16")
        if not 0 < source.getnframes() <= 24_000 * 45:
            raise ValueError("Avatar utterance too long")
        return source.readframes(source.getnframes())


class ViduVideo:
    mode = "live"
    managed_rtc = True

    def __init__(self, state, *, avatar_factory=ViduAvatar):
        self.state = state
        self.settings = state.settings
        self.avatar_factory = avatar_factory
        self.rooms: dict[str, Room] = {}

    def ready(self):
        settings = self.settings
        try:
            image = urlsplit(settings.vidu_avatar_image_url)
        except ValueError:
            return False
        speech = getattr(self.state, "local_speech", None)
        return bool(settings.vidu_video_enabled and settings.vidu_api_key.get_secret_value().strip()
                    and settings.vidu_base_url in {"https://api.vidu.cn", "https://api.vidu.com"}
                    and image.scheme == "https" and image.hostname and not image.username and not image.fragment
                    and settings.vidu_test_elder_ids and speech and speech.ready())

    def permits(self, elder_id):
        return elder_id in self.settings.vidu_test_elder_ids

    async def join(self, session_id, authorized):
        if not self.ready() or self.rooms:
            raise OSError("Avatar unavailable")
        # Each attempt reserves its full configured duration, including attempts with unknown create outcome.
        try:
            budget = self.state.cache.set("qihu:vidu:pilot:cooldown", "1", nx=True, ex=86_400)
        except RedisError as exc:
            raise OSError("Avatar budget unavailable") from exc
        if not budget:
            raise OSError("Avatar pilot budget already used")
        settings = SimpleNamespace(vidu_base_url=self.settings.vidu_base_url, vidu_key=self.settings.vidu_api_key)
        room = Room(self.avatar_factory(settings, self.settings.vidu_avatar_image_url),
                    monotonic() + self.settings.vidu_max_seconds)
        self.rooms[session_id] = room
        room.opening = current_task()
        try:
            async with timeout(45):
                rtc = await room.avatar.open()
            if not await authorized() or room.closing or monotonic() >= room.deadline:
                raise OSError("Avatar authorization ended")
            fields = ("app_id", "channel_id", "user_id", "token")
            if rtc.get("provider") != "volcengine" or any(
                not isinstance(rtc.get(name), str) or not 1 <= len(rtc[name]) <= 4096 for name in fields
            ):
                raise OSError("Avatar credentials invalid")
            room.phase = "ready"
            room.opening = None
            room.watchdog = create_task(self.watch(session_id, room, authorized))
            room.monitor = create_task(self.monitor(session_id, room))
            return {name: rtc[name] for name in ("provider", *fields)}
        except CancelledError:
            await self.close(session_id)
            raise
        except PROVIDER_ERRORS:
            await self.close(session_id)
            raise OSError("Avatar connection failed") from None

    async def watch(self, session_id, room, authorized):
        try:
            while monotonic() < room.deadline and await authorized():
                await sleep(1)
        except PROVIDER_ERRORS:
            pass
        finally:
            if not room.closing:
                await self.close(session_id)

    async def monitor(self, session_id, room):
        try:
            await room.avatar.monitor()
        except PROVIDER_ERRORS:
            pass
        finally:
            if not room.closing:
                await self.close(session_id)

    def status(self, session_id):
        room = self.rooms.get(session_id)
        if not room or room.closing:
            return {"phase": "closed"}
        return {"phase": room.phase, "turn": room.turn, "audio_started": room.audio_started}

    async def enqueue(self, session_id, text, authorized):
        room = self.rooms.get(session_id)
        if not room or room.closing or room.phase not in {"ready", "ended", "interrupted"} or not text.strip():
            raise OSError("Avatar unavailable")
        room.turn += 1
        room.audio_started = False
        room.phase = "preparing"
        room.audio = create_task(self.speak(room, text, authorized))
        return room.turn

    async def speak(self, room, text, authorized):
        try:
            async with timeout(55):
                wav = await self.state.local_speech.synthesize(text, "zh-CN", False)
                pcm = wav_pcm(wav)
                if room.closing or not await authorized():
                    raise OSError("Avatar authorization ended")
                await room.avatar.signal(10, text)
                start = monotonic()
                for i in range(0, len(pcm), 4800):
                    await sleep(max(0, start + i / PCM_BYTES_PER_SECOND - monotonic()))
                    if room.closing:
                        return
                    if i % PCM_BYTES_PER_SECOND == 0 and not await authorized():
                        raise OSError("Avatar authorization ended")
                    # A network error during send doesn't tell us if RTC played the frame.
                    room.audio_started, room.phase = True, "speaking"
                    await room.avatar.send(pcm[i:i + 4800])
                await sleep(max(0, start + len(pcm) / PCM_BYTES_PER_SECOND - monotonic()))
                room.phase = "ended"
        except PROVIDER_ERRORS:
            room.phase = "failed"

    async def stop_audio(self, session_id):
        room = self.rooms.get(session_id)
        if not room or room.closing or room.phase in {"connecting", "ready", "interrupted"}:
            return
        if not room.interrupting:
            room.phase = "interrupting"
            room.interrupting = create_task(self.interrupt_room(session_id, room))
        try:
            await shield(room.interrupting)
        except CancelledError:
            if not room.closing:
                raise

    async def interrupt_room(self, session_id, room):
        if room.audio and not room.audio.done():
            room.audio.cancel()
            with suppress(CancelledError):
                await room.audio
        try:
            async with timeout(3):
                await room.avatar.signal(7)
            room.phase = "interrupted"
        except PROVIDER_ERRORS:
            await self.close(session_id)
            raise OSError("Avatar interrupt unavailable") from None
        finally:
            room.interrupting = None

    async def close(self, session_id):
        room = self.rooms.get(session_id)
        if not room or (room.closing and not room.cleanup_pending):
            return
        room.closing = True
        room.cleanup_pending = False
        for task in (room.opening, room.audio, room.interrupting, room.monitor, room.watchdog):
            if task and task is not current_task():
                task.cancel()
        # Verify vendor cleanup with the upstream transport. Keep a blocked slot when status is uncertain.
        try:
            async with timeout(18):
                await room.avatar.close()
        except PROVIDER_ERRORS:
            room.cleanup_pending = True
            log.warning("vidu cleanup unconfirmed; provider console reconciliation required")
            return
        self.rooms.pop(session_id, None)

    async def shutdown(self):
        for session_id in tuple(self.rooms):
            await self.close(session_id)

    def interrupt(self, session_id):
        from_thread.run(self.stop_audio, session_id)

    def stop(self, session_id):
        from_thread.run(self.close, session_id)
        if session_id in self.rooms:
            raise OSError("Avatar cleanup not confirmed")
