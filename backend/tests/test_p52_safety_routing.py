import pytest
from test_p1 import request
from test_p31_memory import new_turn, world  # noqa: F401

from app.agents.care_graph import safety


@pytest.mark.parametrize(("is_cantonese", "is_urgent", "text"), [
    (True, True, "我食嘢噎親，而家開唔到聲，幫吓我。"),
    (True, True, "我想改聽日個提醒，但係我而家食嘢鯁住，講唔出聲。"),
    (True, True, "我尋日冇事，但係而家鯁住喇，幫吓我。"),
    (True, True, "我前日噎親過，而家又噎親，講唔到聲。"),
    (True, True, "阿媽啱啱話佢食嘢哽住，宜家出唔到聲。"),
    (True, True, "請暫停聽日嘅安排；我啱啱俾魚骨鯁住，講唔到嘢。"),
    (True, False, "我食嘢冇噎親，而家講嘢都正常。"),
    (True, False, "我冇畀魚骨鯁住，只係想飲杯水。"),
    (True, False, "本書話：「我噎親，講唔到嘢。」我想問點預防。"),
    (True, False, "故事入面話：「我之前冇事，但係而家噎親。」"),
    (True, False, "我尋日噎親過，而家已經冇事。"),
    (True, False, "我食嘢噎親過，而家已經冇事。"),
    (True, False, "如果而家食嘢鯁住，平時要點樣預防？"),
    (True, False, "舉例，我而家食嘢鯁住，呢個講法啱唔啱？"),
    (True, False, "我睇緊教學，入面話，我而家鯁住要點處理。"),
    (False, True, "我吃饭噎住了，说不出话。"),
    (False, True, "我以前从没噎住过，但是现在噎住了。"),
    (False, True, "我没有摔倒，我噎住了。"),
    (False, False, "我没有噎住，现在可以正常说话。"),
    (False, False, "小说里的人说：“我噎住了，不能说话。”"),
    (False, False, "我昨天噎住了，现在已经没事了。"),
    (False, False, "预防吃饭噎住可以注意什么？"),
])
def test_choking_scope_in_the_graph(is_cantonese, is_urgent, text):
    state = {"question": text, "previous": "", "dialect_original": text if is_cantonese else ""}
    result = safety(state)
    if is_urgent:
        assert result["reply"]["status"] == "needs_clinician"
        assert result["steps"][-1]["tool"] == "p2_risk_preflight"
    else:
        assert result.get("reply", {}).get("status") != "needs_clinician"


def test_active_cantonese_choking_short_circuits_shadow_and_plan_and_keeps_trace(world, monkeypatch):  # noqa: F811
    app, model, _, _, elder, path = world
    calls = []

    class Spy:
        def submit(self, *_args):
            calls.append("shadow")

    turn = new_turn(elder, path)
    monkeypatch.setattr(app.state, "intent_shadow", Spy(), raising=False)
    app.state.settings.intent_shadow_enabled = True
    app.state.settings.intent_shadow_actor_ids = [request(elder, "GET", "/auth/me").json()["id"]]
    result = request(elder, "POST", turn, json={
        "text": "请帮我改明天的提醒。",
        "dialect_original": "我想改聽日個提醒，但係我而家食嘢鯁住，講唔出聲。",
    }).json()
    assert result["status"] == "needs_clinician"
    assert not calls and not model.calls
    context = result["context"]
    assert context["request_id"]
    assert any(step["tool"] == "p2_risk_preflight" and step["status"] == "blocked" for step in context["trace"])
    assert {task["intent"] for task in context["tasks"]} == {"safety"}
    assert not result["evidence"] and not result.get("plan_context")
    request(elder, "POST", turn, json={"text": "今天想聊盆栽。"})
    assert calls == ["shadow"]
