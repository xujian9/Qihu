"""Unit tests for Breeze-TTS 2 local speech adapter and fallback behavior."""

from __future__ import annotations

import asyncio
import io
import wave

import httpx

from app.services.local_speech import BreezeSpeech, pcm16_to_wav


def test_pcm16_to_wav_wraps_valid_riff_header():
    pcm = b"\x00\x10\xff\x0f" * 200  # 400 samples (800 bytes)
    wav_bytes = pcm16_to_wav(pcm, sample_rate=24000)
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 24000
        assert wf.getnframes() == 400


def test_breeze_speech_synthesizes_and_retries_on_409():
    calls = {"count": 0}
    pcm = b"\x01\x02" * 400

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        assert request.url.path == "/v1/audio/speech"
        if calls["count"] == 1:
            return httpx.Response(409, json={"error": "busy"})
        return httpx.Response(
            200,
            content=pcm,
            headers={"Content-Type": "audio/pcm", "X-Sample-Rate": "24000", "X-Sample-Format": "s16le"},
        )

    speech = BreezeSpeech("http://127.0.0.1:8080", transport=httpx.MockTransport(handler))
    assert speech.configured is True
    wav_bytes = asyncio.run(speech.synthesize("奶奶，喝口温水吧。", "zh-CN", slow=True))
    assert calls["count"] == 2
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getframerate() == 24000
        assert wf.getnframes() == 400


def test_breeze_speech_rejects_non_loopback_and_falls_back():
    class FakeFallback:
        def ready(self) -> bool:
            return True

        async def synthesize(self, text: str, language: str, slow: bool) -> bytes:
            return pcm16_to_wav(b"\x00\x00" * 200, sample_rate=16000)

    bad = BreezeSpeech("http://192.168.1.10:8080", fallback=FakeFallback())
    assert bad.configured is False
    assert bad.ready() is True

    def fail_connect(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("breeze-server offline", request=request)

    offline = BreezeSpeech(
        "http://127.0.0.1:8080",
        fallback=FakeFallback(),
        transport=httpx.MockTransport(fail_connect),
    )
    wav_bytes = asyncio.run(offline.synthesize("你好", "zh-CN", slow=False))
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getframerate() == 16000
        assert wf.getnframes() == 200
