import asyncio
import json
from base64 import b64encode
from io import BytesIO
from wave import open as wav_open

import httpx
import pytest

from app.services.authorized_voice import ENDPOINT, DoubaoVoice
from app.services.local_asr import MandarinStream
from app.services.local_vision import COLORS, question_choices, read_labels


def test_vision_drops_ambiguous_predictions_and_selects_question_topic():
    colors, _ = question_choices("杯子是什么颜色？")
    assert colors is COLORS
    assert read_labels("Blue.", colors, False) == ("蓝色",)
    assert not read_labels("Blue or green", colors, False)
    assert not read_labels("not blue", colors, False)
    assert not read_labels("unknown", colors, False)


def test_mandarin_stream_preserves_real_endpoint_result():
    class Recognizer:
        def AcceptWaveform(self, data):  # noqa: N802 - Vosk native interface
            return data == b"last"

        def PartialResult(self):  # noqa: N802
            return '{"partial":"天 气"}'

        def Result(self):  # noqa: N802
            return '{"text":"天 气 很 好"}'

    async def scenario():
        stream = MandarinStream(Recognizer())
        assert await stream.feed(b"first") == "天气"
        assert not stream.endpoint_text
        assert await stream.feed(b"last") == "天气很好"
        assert await stream.finish() == "天气很好"

    asyncio.run(scenario())


def test_authorized_voice_adapter_uses_existing_id_and_returns_pcm_as_wav():
    def respond(request):
        assert str(request.url) == ENDPOINT
        assert request.headers["X-Api-Key"] == "fixture-only"
        params = json.loads(request.content)["req_params"]
        assert params == {"text": "试听合成语音。", "speaker": "registered-voice",
                          "audio_params": {"format": "pcm", "sample_rate": 24000}}
        frames = [{"code": 0, "data": b64encode(bytes(480)).decode()}, {"code": 20000000}]
        return httpx.Response(200, text="\n".join(map(json.dumps, frames)))

    provider = DoubaoVoice("fixture-only", "test-resource", {"registered-voice": "speaker"},
                          transport=httpx.MockTransport(respond))
    assert provider.accepts("speaker", "registered-voice")
    assert not provider.accepts("other-speaker", "registered-voice")
    with pytest.raises(OSError):
        asyncio.run(provider.preview_async("unregistered", "试听合成语音。"))
    sample = asyncio.run(provider.preview_async("registered-voice", "试听合成语音。"))
    with wav_open(BytesIO(sample.wav), "rb") as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()) == (1, 2, 24000, 240)
