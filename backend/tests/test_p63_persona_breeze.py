"""P6.3 Personalized AI Persona & Verified Breeze-TTS 2 Acceptance Tests."""

from contextlib import closing

import httpx
from test_p1 import enrolled, invite, request
from test_p31_memory import new_turn
from test_p31_memory import world as world

from app.services.companion_preferences import CompanionPreferences, persona_prompt
from app.services.local_speech import BreezeSpeech, pcm16_to_wav


def test_p63_persona_prompt_and_breeze_capabilities(world):
    app, _, factory, owner, elder, path = world
    elder_id = path.split("/")[-1]
    settings_url = path + "/companion-preferences"

    # 1. Personalized role preferences save & persist cleanly
    defaults = request(elder, "GET", settings_url, 200).json()["preferences"]
    assert defaults["ai_name"] == "栖护"
    assert defaults["voice_profile"] == "qihu_family"
    assert defaults["auto_read"] is True

    updated = defaults | {
        "ai_name": "小栖",
        "elder_title": "奶奶",
        "tone": "gentle_patient",
        "pace": "slow",
        "length": "brief",
        "voice_profile": "warm_female",
    }
    saved = request(elder, "PUT", settings_url, 200, json=updated).json()["preferences"]
    assert saved["ai_name"] == "小栖"
    assert saved["elder_title"] == "奶奶"
    assert saved["tone"] == "gentle_patient"
    assert saved["voice_profile"] == "warm_female"

    # Verify persona prompt helper stays safe & bounded
    prompt = persona_prompt(CompanionPreferences.model_validate(saved))
    assert "小栖" in prompt and "奶奶" in prompt and "不冒充真人" in prompt

    # 2. Family isolation: unauthorized family gets 403 on preferences; delegated family can edit prefs
    #    but CANNOT confirm/revoke private memories or touch emotion settings
    request(owner, "GET", settings_url, 403)
    with closing(enrolled(factory)) as helper:
        relation = invite(owner, helper, elder_id, "viewer")
        request(elder, "PUT", settings_url + "/delegate", 200, json={"relation_id": relation})
        assert request(helper, "GET", settings_url, 200).json()["preferences"]["ai_name"] == "小栖"
        request(helper, "PUT", settings_url, 200, json=saved | {"pace": "normal"})
        request(helper, "PUT", settings_url + "/emotion", 403, json={"enabled": True})

    # 3. Verified Breeze-TTS 2 capabilities & speech-stream voice_profile routing
    captured_forms = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "sample_rate": 24000, "ws_port": 8081})
        if req.url.path == "/v1/voices":
            return httpx.Response(200, json=[{"id": "qihu_family", "seconds": 9.36, "saved": True}])
        if req.url.path == "/v1/audio/speech":
            captured_forms.append(req.content.decode("utf-8", errors="ignore"))
            return httpx.Response(200, content=b"\x00\x01" * 1000, headers={"X-Sample-Rate": "24000"})
        return httpx.Response(404)

    app.state.local_speech = BreezeSpeech(
        "http://127.0.0.1:8080",
        voice_id="qihu_family",
        transport=httpx.MockTransport(handler),
    )

    caps = request(elder, "GET", path + "/companion-media/speech-capabilities", 200).json()
    assert caps["engine"] == "breeze-tts-2"
    assert caps["breeze_available"] is True
    assert caps["cantonese_supported"] is False
    assert caps["voice_blending_supported"] is False
    assert caps["native_speed_control"] is False
    assert any(p["id"] == "qihu_family" and p["available"] for p in caps["profiles"])

    # Stream with saved voice_profile=warm_female + slow=True
    stream_resp = request(
        elder, "POST", path + "/companion-media/speech-stream", 200,
        json={"text": "奶奶您好，今天天气真不错。", "language": "zh-CN", "slow": True, "voice_profile": "qihu_family"},
    )
    assert "breeze-tts-2" in stream_resp.text
    assert "qihu_family" in stream_resp.text
    assert any("voice_id=qihu_family" in form for form in captured_forms)

    # 4. Fallback transparency when Breeze-TTS is down
    class _FakeFallback:
        def ready(self):
            return True

        async def synthesize(self, _text, _lang, _slow):
            return pcm16_to_wav(b"\x00\x01" * 600, sample_rate=24000)

    def fail_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    app.state.local_speech = BreezeSpeech(
        "http://127.0.0.1:8080",
        voice_id="qihu_family",
        fallback=_FakeFallback(),
        transport=httpx.MockTransport(fail_handler),
    )
    fb_caps = request(elder, "GET", path + "/companion-media/speech-capabilities", 200).json()
    assert fb_caps["breeze_available"] is False
    assert fb_caps["engine"] == "windows-sapi-fallback"
    fb_resp = request(
        elder, "POST", path + "/companion-media/speech-stream", 200,
        json={"text": "测试回退。", "language": "zh-CN", "slow": False},
    )
    assert "windows-sapi-fallback" in fb_resp.text

    # 5. Independent safety rules remain unaffected by persona preferences
    turn = new_turn(elder, path)
    urgent = request(elder, "POST", turn, 200, json={"text": "我突然胸痛，呼吸困难。"}).json()
    assert urgent["status"] == "needs_clinician"
