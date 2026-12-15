"""P2-1 voice pipeline verification: config wiring, Cantonese safety normalization, and E2E ASR->turn->TTS."""

import json
from contextlib import asynccontextmanager
from io import BytesIO
from wave import open as open_wave

import fakeredis
import pytest
from test_p1 import request
from test_p31_memory import world  # noqa: F401 - pytest fixture

from app.core.config import Settings
from app.main import create_app
from app.services.dialect_text import dialect_safety, normalize_cantonese
from app.services.local_vision import LocalVision


def make_wav_bytes() -> bytes:
    buf = BytesIO()
    with open_wave(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x01\x00" * 160)
    return buf.getvalue()


class FakeSpeechProvider:
    def ready(self) -> bool:
        return True

    async def synthesize(self, text: str, language: str = "zh-CN", slow: bool = False) -> bytes:
        assert text
        assert language in {"zh-CN", "zh-HK", "en-US"}
        return make_wav_bytes()


class FakeAsrStream:
    def __init__(self, transcript: str):
        self.transcript = transcript
        self.bytes_seen = 0

    async def feed(self, pcm: bytes) -> str:
        self.bytes_seen += len(pcm)
        return self.transcript[:3]

    async def finish(self) -> str:
        return self.transcript if self.bytes_seen else ""


class FakeAsrRouter:
    languages = ("zh-CN", "zh-HK")

    @asynccontextmanager
    async def open(self, language: str):
        if language == "zh-HK":
            yield FakeAsrStream("我心口好痛，請幫我叫白車")
        else:
            yield FakeAsrStream("今天天气真好，想聊聊天")


def test_cantonese_colloquial_safety_and_negative_controls():
    assert "救护车" in normalize_cantonese("請幫我叫白車")
    assert "胸闷" in normalize_cantonese("我而家心口翳悶")
    assert "半边身无力" in normalize_cantonese("我半邊身冇力")
    assert "急救" in dialect_safety("請幫我叫白車")
    assert "急救" in dialect_safety("我啱啱仆親暈咗")
    assert "急救" in dialect_safety("我啱啱仆親起唔到身")
    # Negative and reported speech controls must NOT trigger false emergency triage
    assert dialect_safety("唔使叫白車，我冇事") == ""
    assert dialect_safety("電影入面佢講幫我叫白車") == ""


def test_local_vision_origin_validation_and_config_wiring(tmp_path):
    with pytest.raises(ValueError):
        LocalVision(origin="https://evil.example.com:8073")
    vision = LocalVision(origin="http://127.0.0.1:8073/")
    assert vision.origin == "http://127.0.0.1:8073"

    settings = Settings(
        _env_file=None,
        database_url="sqlite://",
        jwt_secret="tests-only-configuration-xxxxxxxxxxxx",
        personal_memory_dir=tmp_path / "mem",
        local_vision_url="http://127.0.0.1:8073",
    )
    app = create_app(settings, cache=fakeredis.FakeRedis(decode_responses=True))
    assert getattr(app.state, "p7_vision_provider", None) is not None
    assert app.state.p7_vision_provider.origin == "http://127.0.0.1:8073"


def test_voice_e2e_mandarin_and_cantonese_asr_turn_and_tts(world):  # noqa: F811
    app, _, _, family_client, elder_client, path = world
    app.state.stream_asr = FakeAsrRouter()
    app.state.local_speech = FakeSpeechProvider()
    headers = {"origin": app.state.settings.cors_origins[0]}

    # Family can read real media status (but cannot invoke elder ASR)
    status = request(family_client, "GET", path + "/companion-media").json()
    assert status["speech"] == "local_stream"
    assert status["asr"] == "configured"
    assert set(status["asr_languages"]) == {"zh-CN", "zh-HK"}

    # Elder opens Mandarin ASR stream -> receives transcript -> confirms -> sends turn -> streams TTS WAV
    pcm = b"\x10\x05" * 1600
    with elder_client.websocket_connect(f"/api/v1{path}/companion-media/asr-stream?language=zh-CN", headers=headers) as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(pcm)
        ws.send_text("end")
        frames = []
        for _ in range(10):
            msg = ws.receive_json()
            frames.append(msg)
            if msg["type"] == "final":
                break
    final_zh = next(item for item in frames if item["type"] == "final")
    assert final_zh["text"] == "今天天气真好，想聊聊天"

    convo = request(elder_client, "POST", path + "/conversations", 201, json={"title": "语音测试"}).json()
    turn = request(
        elder_client, "POST", f"{path}/conversations/{convo['id']}/turns", 200,
        json={
            "text": final_zh["text"],
            "speech": {"original": final_zh["text"], "language": "zh-CN", "confirmed": True, "source": "server"},
        },
    )
    answer = turn.json()["answer"]
    assert answer

    tts = request(
        elder_client, "POST", path + "/companion-media/speech-stream", 200,
        json={"text": answer, "language": "zh-CN", "slow": False},
    )
    ndjson = [json.loads(line) for line in tts.text.strip().splitlines() if line.strip()]
    assert any(item["type"] == "audio" and item["wav"] for item in ndjson)
    assert ndjson[-1]["type"] == "end"

    # Elder opens Cantonese ASR stream -> emergency phrase triggers needs_clinician after confirmation
    with elder_client.websocket_connect(f"/api/v1{path}/companion-media/asr-stream?language=zh-HK", headers=headers) as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(pcm)
        ws.send_text("end")
        yue_frames = []
        for _ in range(10):
            msg = ws.receive_json()
            yue_frames.append(msg)
            if msg["type"] == "final":
                break
    final_yue = next(item for item in yue_frames if item["type"] == "final")
    assert final_yue["needs_confirmation"] is True
    assert "救护车" in final_yue["normalized"]

    urgent = request(
        elder_client, "POST", f"{path}/conversations/{convo['id']}/turns", 200,
        json={
            "text": final_yue["normalized"],
            "dialect_original": final_yue["text"],
            "speech": {"original": final_yue["text"], "language": "zh-HK", "confirmed": True, "source": "server"},
        },
    )
    assert urgent.json()["status"] == "needs_clinician"
