import asyncio
import json
from contextlib import asynccontextmanager
from io import BytesIO
from wave import open as wave_open

import httpx
import pytest
from companion_engine.call_providers import ViduAvatar
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_p1 import request
from test_p31_memory import new_turn, world  # noqa: F401

from app.services.vidu_video import ViduVideo


def wav():
    output = BytesIO()
    with wave_open(output, "wb") as audio:
        audio.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\0" * 4800)
    return output.getvalue()


class LocalSpeech:
    def ready(self):
        return True

    async def synthesize(self, text, language, slow):
        return wav()


class Avatar:
    def __init__(self, _settings, image):
        assert image == "https://example.org/avatar.png"
        self.events = []

    async def open(self):
        return {"provider": "volcengine", "app_id": "app", "channel_id": "room", "user_id": "viewer", "token": "test"}

    async def monitor(self):
        await asyncio.Future()

    async def signal(self, kind, text=""):
        self.events.append((kind, text))

    async def send(self, audio):
        self.events.append(audio)

    async def close(self):
        self.events.append("closed")


def enable(app, path):
    app.state.settings.vidu_video_enabled = True
    app.state.settings.vidu_api_key = SecretStr("fixture-only")
    app.state.settings.vidu_avatar_image_url = "https://example.org/avatar.png"
    app.state.settings.vidu_test_elder_ids = [path.rsplit("/", 1)[-1]]
    app.state.local_speech = LocalSpeech()
    app.state.p7_video_provider = ViduVideo(app.state, avatar_factory=Avatar)
    return app.state.p7_video_provider


def test_managed_rtc_uses_only_authorized_reply_and_closes(world):  # noqa: F811
    app, _, _, family, elder, path = world
    provider = enable(app, path)
    start = path + "/companion-media/video-sessions"
    request(family, "POST", start, 403)
    with TestClient(app) as client:
        client.cookies.update(elder.cookies)
        check_session(client, family, path, provider, start)


def check_session(elder, family, path, provider, start):
    session = request(elder, "POST", start, 201).json()
    assert session["transport"] == "managed_rtc"
    base = start + "/" + session["session_id"]
    url = base + "/managed-rtc"
    request(family, "POST", url, 403)
    joined = request(elder, "POST", url)
    assert joined.json()["token"] == "test" and joined.headers["cache-control"] == "no-store"
    request(elder, "POST", url, 503)
    room = provider.rooms[session["session_id"]]
    turn = new_turn(elder, path)
    payload = {"video_session_id": session["session_id"]}
    reply = request(elder, "POST", turn, json=payload | {"text": "你好。"}).json()
    assert reply["video_delivery"] == "live" and reply["video_turn"] == 1
    urgent = request(elder, "POST", turn, json=payload | {"text": "我突然胸痛，呼吸困难。"}).json()
    assert urgent["status"] == "needs_clinician" and urgent["video_delivery"] == "screen_only"
    assert provider.status(session["session_id"])["turn"] == 1
    request(elder, "POST", base + "/interrupt", 204)
    assert room.avatar.events[-1] == (7, "")
    request(elder, "DELETE", base, 204)
    assert room.avatar.events[-1] == "closed"
    request(elder, "GET", url, 404)


def test_vidu_sends_paced_pcm_and_enforces_single_daily_attempt(world):  # noqa: F811
    app, _, _, _, _, path = world
    provider = enable(app, path)

    async def authorized():
        return True

    async def run():
        await provider.join("one", authorized)
        room = provider.rooms["one"]
        await provider.enqueue("one", "回复文字", authorized)
        await room.audio
        assert room.avatar.events == [(10, "回复文字"), b"\0" * 4800]
        assert provider.status("one")["phase"] == "ended"
        await provider.close("one")
        with pytest.raises(OSError, match="budget"):
            await provider.join("two", authorized)

    asyncio.run(run())


def test_interrupt_serializes_new_reply_and_deduplicates_stop(world):  # noqa: F811
    app, _, _, _, _, path = world
    provider = enable(app, path)

    async def authorized():
        return True

    async def run():
        stopped, resume = asyncio.Event(), asyncio.Event()
        await provider.join("one", authorized)
        room = provider.rooms["one"]
        signal = room.avatar.signal

        async def delayed(kind, text=""):
            if kind == 7:
                stopped.set()
                await resume.wait()
            await signal(kind, text)

        room.avatar.signal = delayed
        try:
            await provider.enqueue("one", "第一条回复", authorized)
            await room.audio
            first = asyncio.create_task(provider.stop_audio("one"))
            await asyncio.wait_for(stopped.wait(), 1)
            second = asyncio.create_task(provider.stop_audio("one"))
            assert provider.status("one")["phase"] == "interrupting"
            with pytest.raises(OSError, match="unavailable"):
                await provider.enqueue("one", "仍不能发送", authorized)
            resume.set()
            await asyncio.gather(first, second)
            await provider.stop_audio("one")
            await provider.enqueue("one", "第二条回复", authorized)
            await room.audio
            assert [event for event in room.avatar.events if isinstance(event, tuple)] == [
                (10, "第一条回复"), (7, ""), (10, "第二条回复"),
            ]
        finally:
            await provider.close("one")

    asyncio.run(run())


def test_upstream_protocol_http_websocket_and_cleanup(world, monkeypatch):  # noqa: F811
    app, _, _, _, _, path = world
    provider = enable(app, path)
    provider.avatar_factory = ViduAvatar
    seen = []

    def service(req):
        seen.append((req.method, req.url.path))
        assert req.headers["Authorization"] == "Token fixture-only"
        if req.method == "POST":
            assert json.loads(req.content) == {
                "model": "vidu-s2", "image_uri": "https://example.org/avatar.png",
                "managed_rtc": {"provider": "volcengine", "enable_recording": False},
            }
            return httpx.Response(200, json={"live": {"id": "fake-id"}, "client_secret": "server-only",
                "managed_rtc": {"provider": "volcengine", "app_id": "app", "channel_id": "room",
                                "user_id": "viewer", "token": "test"}})
        return httpx.Response(200, json={"live": {"status": "ended"}})

    client_type = httpx.AsyncClient

    @asynccontextmanager
    async def client(**kwargs):
        async with client_type(transport=httpx.MockTransport(service), **kwargs) as instance:
            yield instance

    class Socket:
        async def recv(self):
            return '{"type":2,"payload":{"conn_init_ack":{"success":true}}}'

        async def send(self, frame):
            seen.append(json.loads(frame)["type"] if isinstance(frame, str) else len(frame))

        async def close(self):
            seen.append("socket_closed")

        async def __aiter__(self):
            await asyncio.Future()
            yield ""

    async def connect(url, **_kwargs):
        assert url.startswith("wss://api.vidu.com/live/v1/external-lives/fake-id/stream?")
        assert "client_secret=server-only" in url
        return Socket()

    monkeypatch.setattr("companion_engine.call_providers.httpx.AsyncClient", client)
    monkeypatch.setattr("websockets.asyncio.client.connect", connect)

    async def authorized():
        return True

    async def exercise():
        credentials = await provider.join("session", authorized)
        assert set(credentials) == {"provider", "app_id", "channel_id", "user_id", "token"}
        await provider.enqueue("session", "栖护回复", authorized)
        await provider.rooms["session"].audio
        await provider.stop_audio("session")
        await provider.close("session")
        assert seen == [("POST", "/live/s_avatar/component"), 1, 10, 4800, 7, 5,
                        "socket_closed", ("GET", "/live/v1/lives/fake-id")]

    asyncio.run(exercise())
