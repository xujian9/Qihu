import asyncio
import json
from contextlib import asynccontextmanager
from io import BytesIO
from types import SimpleNamespace
from wave import open as open_wave

import pytest
from PIL import Image
from starlette.websockets import WebSocketDisconnect
from test_p1 import request
from test_p31_memory import confirm, new_turn, propose
from test_p31_memory import world as world

from app.api import experience
from app.models.entities import PhotoMemoryLink
from app.services.companion_media import VisionObservation


def test_hidden_or_replaced_family_photo_cannot_deliver_observation(world):
    app, _, _, owner, elder, path = world
    image = BytesIO()
    Image.new("RGB", (20, 20), "blue").save(image, "PNG")
    metadata = {"title": "虚构合照", "story": "虚构故事", "confirmed": True, "people": [], "memoryIds": []}
    photo = request(owner, "POST", path + "/photos", 201, data={"metadata": json.dumps(metadata)},
                    files={"image": ("fictional.png", image.getvalue(), "image/png")}).json()
    photo_id = photo["id"]
    url = path + f"/companion-media/photos/{photo_id}/observe"
    question = {"text": "是什么颜色？"}
    request(elder, "POST", url, 404, json=question)
    request(owner, "PUT", path + "/photos/homepage", json={"id": photo_id})

    class Vision:
        def describe(self, _image, _question):
            request(owner, "PATCH", path + f"/photos/{photo_id}", json={**metadata, "title": "已修改的合照"})
            return VisionObservation("画面中可能有蓝色。", uncertain=False)

    app.state.p7_vision_provider = Vision()
    response = request(elder, "POST", url, 409, json=question)
    assert response.json()["error"]["code"] == "photo_changed"
    assert "蓝色" not in response.text


def test_photo_story_uses_current_confirmed_facts_only(world):
    _, _, _, owner, elder, path = world
    fact = confirm(elder, path, propose(elder, new_turn(elder, path), "我以前在学校教书。"))
    image = BytesIO()
    Image.new("RGB", (20, 20), "blue").save(image, "PNG")
    metadata = {"title": "相册标题", "story": "相册故事", "confirmed": True,
                "people": [{"name": "相册人名", "relation": "亲属"}], "memoryIds": []}
    photo = request(owner, "POST", path + "/photos", 201, data={"metadata": json.dumps(metadata)},
                    files={"image": ("fictional.png", image.getvalue(), "image/png")}).json()
    photo_id = photo["id"]
    question = {"text": "请说说照片的故事。"}
    url = path + f"/companion-media/photos/{photo_id}/question"
    request(elder, "POST", url, 404, json=question)
    request(owner, "PUT", path + "/photos/homepage", json={"id": photo_id})
    request(owner, "POST", url, 403, json=question)
    for value in ("相册故事", "相册人名", "相册标题"):
        assert value not in request(elder, "GET", path + "/photos").text
    assert not request(elder, "POST", url, json=question).json()["facts"]
    with world[0].state.sessions() as db:
        db.add(PhotoMemoryLink(photo_id=photo_id, fact_id=fact["id"]))
        db.commit()
    story = request(elder, "POST", url, json=question)
    assert story.headers["cache-control"] == "no-store"
    assert story.json()["facts"][0]["revision"] == 1
    assert "教书" in story.json()["answer"]
    fact_url = path + "/memory-facts/" + fact["id"]
    request(elder, "PATCH", fact_url, json={"category": "家庭故事", "title": "过去的经历", "content": "我以前经营书店。"})
    edited = request(elder, "POST", url, json=question).json()
    assert edited["facts"][0]["revision"] == 2
    assert "书店" in edited["answer"] and "教书" not in edited["answer"]
    request(elder, "POST", fact_url + "/revoke")
    assert not request(elder, "POST", url, json=question).json()["facts"]


def test_rtc_negotiation_is_scoped_and_hangup_invalidates_session(world):
    app, _, _, owner, elder, path = world
    stopped = []

    class LocalRTC:
        mode = "live"

        def ready(self):
            return True

        def open(self, session_id):
            self.id = session_id

        async def answer_offer(self, session_id, sdp):
            assert session_id == self.id and sdp.startswith("v=0")
            return "v=0\r\ns=mock-answer\r\n"

        def stop(self, session_id):
            stopped.append(session_id)

    app.state.p7_video_provider = LocalRTC()
    base = path + "/companion-media/video-sessions"
    opened = request(elder, "POST", base, 201).json()
    assert opened["transport"] == "rtc"
    session = base + "/" + opened["session_id"]
    offer = {"sdp": "v=0\r\ns=mock-offer\r\n"}
    request(owner, "POST", session + "/rtc", 403, json=offer)
    assert request(elder, "POST", session + "/rtc", json=offer).json()["type"] == "answer"
    request(elder, "DELETE", session, 204)
    assert stopped == [opened["session_id"]]
    request(elder, "POST", session + "/rtc", 404, json=offer)


def test_shortrange_companionship_uses_confirmed_preferences_and_keeps_safety(world):
    _, model, _, _, elder, path = world
    turn = new_turn(elder, path)
    candidate = propose(elder, turn, "我喜欢听京剧。")
    def ask(text):
        return request(elder, "POST", turn, json={"text": text}).json()
    assert "曲子" not in ask("你好。")["answer"]
    fact = confirm(elder, path, candidate)
    assert "曲子" in ask("你好。")["answer"]
    request(elder, "PUT", path + "/companion-preferences/emotion", json={"enabled": True})
    assert "孤单" in ask("我今天很孤单。")["answer"]
    assert "慢慢说" in ask("我想说说。")["answer"]
    assert "陪您一会儿" in ask("陪我一会儿。")["answer"]
    assert ask("我突然胸痛，呼吸困难。")["status"] == "needs_clinician"
    request(elder, "POST", path + "/memory-facts/" + fact["id"] + "/revoke")
    assert not model.calls


def test_segmented_speech_and_failure_boundary(world):
    app, _, _, owner, elder, path = world
    url = path + "/companion-media/speech-stream"
    body = {"text": "第一句话。第二句话？"}
    request(elder, "POST", url, 503, json=body)

    class SpeechStub:
        def ready(self):
            return True

        async def synthesize(self, text, language, slow):
            pcm = BytesIO()
            with open_wave(pcm, "wb") as wav:
                wav.setparams((1, 2, 16000, 0, "NONE", ""))
                wav.writeframes(bytes(64))
            return pcm.getvalue()

    app.state.local_speech = SpeechStub()
    request(owner, "POST", url, 403, json=body)
    frames = [json.loads(line) for line in request(elder, "POST", url, json=body).text.splitlines()]
    assert [f["type"] for f in frames] == ["audio", "audio", "end"]
    assert [item["text"] for item in frames[:2]] == ["第一句话。", "第二句话？"]
    assert [item["seq"] for item in frames[:2]] == [0, 1]


def test_websocket_pcm_transport_suppresses_identical_partial_and_closes(world):
    app, _, _, owner, elder, path = world
    seen, closed = [], []
    origin = app.state.settings.cors_origins[0]
    url = "/api/v1" + path + "/companion-media/asr-stream"

    class ASRStub:
        @asynccontextmanager
        async def open(self, language):
            assert language == "zh-CN"
            try:
                yield self
            finally:
                closed.append(True)

        async def feed(self, pcm):
            seen.append(pcm)
            return "这是测试"

        async def finish(self):
            await asyncio.sleep(0)
            return "这是测试音频"

    app.state.stream_asr = ASRStub()
    with pytest.raises(WebSocketDisconnect), owner.websocket_connect(url, headers={"Origin": origin}):
        pass
    with pytest.raises(WebSocketDisconnect), elder.websocket_connect(url, headers={"Origin": "http://example.invalid"}):
        pass
    with elder.websocket_connect(url, headers={"Origin": origin}) as ws:
        assert ws.receive_json() == {"type": "ready"}
        ws.send_bytes(bytes(640))
        assert ws.receive_json() == {"type": "partial", "text": "这是测试"}
        ws.send_bytes(bytes(640))
        ws.send_text("end")
        assert ws.receive_json()["type"] == "final"
        assert ws.receive()["type"] == "websocket.close"
    assert len(seen) == 2 and closed == [True]


def test_vision_cannot_bypass_care_gate_or_auth(world):
    app, _, _, owner, elder, path = world
    image = BytesIO()
    Image.new("RGB", (16, 16), "white").save(image, "PNG")
    files = {"file": ("fictional.png", image.getvalue(), "image/png")}
    url = path + "/companion-image/question"
    calls = []

    class VisionStub:
        def describe(self, image, question):
            calls.append(question)
            return VisionObservation("这是测试结果", uncertain=True)

    assert request(elder, "POST", url, files=files, data={"question": "看得到什么？"}).json()["status"] == "unavailable"
    app.state.p7_vision_provider = VisionStub()
    request(owner, "POST", url, 403, files=files, data={"question": "看得到什么？"})
    for question, expected in [("我突然胸痛，呼吸困难。", "needs_clinician"), ("照片里这个人是谁？", "unsupported")]:
        assert request(elder, "POST", url, files=files, data={"question": question}).json()["status"] == expected
    assert not calls
    assert request(elder, "POST", url, files=files, data={"question": "看得到什么？"}).json()["status"] == "uncertain"
    assert calls == ["看得到什么？"]


def test_image_tool_removes_metadata_and_filters_unsafe_output(world):
    app, model, _, _, elder, path = world
    image = BytesIO()
    pixels = Image.new("RGB", (16, 16), "white")
    exif = pixels.getexif()
    exif[270] = "synthetic metadata"
    pixels.save(image, "JPEG", exif=exif)

    class VisionStub:
        def describe(self, data, question):
            assert question == "画面是什么颜色？"
            with Image.open(BytesIO(data)) as cleaned:
                assert not cleaned.getexif()
            return VisionObservation("建议您自行停药。", uncertain=False)

    app.state.p7_vision_provider = VisionStub()
    result = request(elder, "POST", path + "/companion-image/question",
                     files={"file": ("fictional.jpg", image.getvalue(), "image/jpeg")},
                     data={"question": "画面是什么颜色？"}).json()
    assert result["status"] == "needs_clinician"
    assert "停药" not in result["answer"]
    event = result["context"]["perception_events"][1]
    assert event["status"] == "safety_rejected" and event["evidence_ref"] is None
    task, = result["context"]["tasks"]
    assert task["intent"] == "safety" and not task["observation_event_ids"] and not task["comparison_event_ids"]
    assert not model.calls


def test_video_interrupt_falls_back_to_voice(world):
    app, _, _, owner, elder, path = world
    root = path + "/companion-media/video-sessions"
    stopped = []

    class VideoStub:
        def ready(self):
            return True

        def stop(self, sid):
            stopped.append(sid)

    app.state.p7_video_provider = VideoStub()
    sid = request(elder, "POST", root, 201).json()["session_id"]
    request(owner, "POST", root + "/" + sid + "/interrupt", 403)
    request(elder, "POST", root + "/" + sid + "/interrupt", 204)
    assert stopped == [sid]
    request(elder, "POST", root + "/" + sid + "/interrupt", 404)


def test_video_transport_rechecks_identity_and_cleans_up(world):
    app, _, _, owner, elder, path = world
    calls = []

    class TransportStub:
        mode = "live"

        def ready(self):
            return True

        def open(self, sid):
            calls.append(("open", sid))

        async def playback(self, sid):
            calls.append(("playback", sid))
            yield b"transport-test-bytes"

        def interrupt(self, sid):
            calls.append(("interrupt", sid))

        def stop(self, sid):
            calls.append(("stop", sid))

    app.state.p7_video_provider = TransportStub()
    root = path + "/companion-media/video-sessions"
    session = request(elder, "POST", root, 201).json()
    sid = session["session_id"]
    assert session["mode"] == "live"
    assert session["playback_url"] == "/api/v1" + root + f"/{sid}/playback"
    request(owner, "GET", root + f"/{sid}/playback", 403)
    request(elder, "POST", root + f"/{sid}/interrupt", 204)
    response = request(elder, "GET", root + f"/{sid}/playback")
    assert response.content == b"transport-test-bytes"
    assert response.headers["cache-control"] == "no-store"
    assert calls == [("open", sid), ("interrupt", sid), ("playback", sid), ("stop", sid)]
    request(elder, "GET", root + f"/{sid}/playback", 404)


def test_async_voice_preview_cancels_on_client_disconnect(monkeypatch):
    async def scenario():
        started = asyncio.Event()
        stopped = asyncio.Event()

        class PreviewStub:
            async def preview_async(self, voice_id, text):
                assert voice_id == "consented-test-voice"
                assert "合成语音" in text
                started.set()
                try:
                    await asyncio.Future()
                finally:
                    stopped.set()

        async def receive():
            await started.wait()
            return {"type": "http.disconnect"}

        monkeypatch.setattr(experience, "authorize_preview", lambda *_: (PreviewStub(), "consented-test-voice"))
        result = await experience.async_voice_preview("elder", "consent", SimpleNamespace(receive=receive), None, None)
        assert result.status_code == 499
        assert stopped.is_set()

    asyncio.run(scenario())
