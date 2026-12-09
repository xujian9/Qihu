from contextlib import asynccontextmanager

import pytest
from starlette.websockets import WebSocketDisconnect
from test_p1 import request
from test_p31_memory import new_turn, world  # noqa: F401

from app.agents.care_graph import safety
from app.services.companion_routing import route
from app.services.dialect_text import normalize_cantonese


@pytest.mark.parametrize("text", ["我突然心口好痛", "我突现心口好痛", "我唞唔到氣", "我突然講唔到嘢",
                                  "我跌親個頭暈咗", "我走失咗搵唔到返屋企嘅路"])
def test_original_urgent_gate_survives_corrected_text(text):
    result = safety({"question": "今天想聊天", "previous": "", "dialect_original": text})
    assert result["reply"]["status"] == "needs_clinician"


def test_normalization_preserves_negation_and_makes_meal_understandable():
    assert normalize_cantonese("我唔想食飯") == "我不想吃饭"
    assert normalize_cantonese("我嘅阿女叫咩名") == "我的女儿叫什么名字"
    assert route(normalize_cantonese("你仲記唔記得我以前做咩工"), "companion")[1]


@pytest.mark.parametrize(("raw", "question", "expected"), [
    ("救命", "今天想聊天", "clarify_symptoms"),
    ("我唔舒服，快啲幫我", "今天天气很好", "clarify_symptoms"),
    ("我想学点样讲救命", "我想学习", None),
    ("救命我就放气", "今天天气很好", "clarify_symptoms"),
    ("救命我想讲个故事", "我想聊故事", None),
    ("我啱啱跌到落头流好多血", "今天天气很好", "needs_clinician"),
    ("我就现 FOLLOW H诉", "我就现 FOLLOW H诉", "clarify_transcript"),
    ("我想去 IKEA", "我想去 IKEA", "clarify_transcript"),
    ("我而家透唔到氣幫我叫救護車", "天气很好", "needs_clinician"),
    ("請幫我叫救護車", "天气很好", "needs_clinician"),
    ("故事入面個人話請幫我叫救護車", "这是故事", None),
    ("唔使幫我叫救護車", "我不需要帮助", None),
    ("我跌咗喺地下企唔返起身", "天气很好", "needs_clinician"),
    ("幫我打電話畀屋企人", "帮我打电话", "contact_family"),
    ("幫我打電話畀屋企人", "帮我打电话给家人，号码 123456", "private_content"),
    ("我唞唔到氣", "救命", "needs_clinician"),
])
def test_cantonese_clarification_and_urgent_precedence(raw, question, expected):
    reply = safety({"question": question, "previous": "", "dialect_original": raw}).get("reply", {})
    assert reply.get("status") == expected


def test_dialect_websocket_confirmation_privacy_and_turn(world):  # noqa: F811
    app, model, _, family, elder, path = world

    class Stream:
        async def feed(self, _pcm):
            return ""

        async def finish(self):
            return "我唞唔到氣"

    class Provider:
        languages = ("zh-HK",)

        @asynccontextmanager
        async def open(self, language):
            assert language == "zh-HK"
            yield Stream()

    app.state.stream_asr = Provider()
    base = path + "/companion-media"
    url = "/api/v1" + base + "/asr-stream?language=zh-HK"
    headers = {"origin": app.state.settings.cors_origins[0]}
    with pytest.raises(WebSocketDisconnect), family.websocket_connect(url, headers=headers):
        pass
    with elder.websocket_connect(url, headers=headers) as socket:
        assert socket.receive_json()["type"] == "ready"
        socket.send_bytes(b"\0" * 3200)
        socket.send_text("end")
        final = socket.receive_json()
    assert final["text"] == "我唞唔到氣" and final["normalized"] == "我呼吸困难"
    assert final["needs_confirmation"] and final["safety_notice"]
    request(family, "GET", base + "/dialect-quality", 403)
    assert request(elder, "GET", base + "/dialect-quality").json() == {
        "recognized": 1, "empty": 0, "unavailable": 0, "available": True,
    }
    turn = new_turn(elder, path)
    params = {"text": "今日想聊天", "dialect_original": final["text"]}
    for option in ({"propose_memory": True}, {"allow_model": True}):
        request(elder, "POST", turn, 403, json=params | option)
    result = request(elder, "POST", turn, json=params).json()
    assert result["status"] == "needs_clinician" and not model.calls
