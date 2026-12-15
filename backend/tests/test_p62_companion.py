import logging

import pytest
from sqlalchemy import func, select
from test_p1 import request
from test_p31_memory import confirm, new_turn, propose, world  # noqa: F401

from app.models.entities import ConversationMessage, MemoryCandidate
from app.rag.safety import current_chest_or_breathing


@pytest.mark.parametrize("text,status,tool,reply", [
    ("你好。", "model_unavailable", "local_response", "您今天想聊些什么"),
    ("我今天很开心。", "model_unavailable", "local_response", "高兴"),
    ("你好，我身体不舒服。", "clarify_symptoms", "wellbeing_check", "您哪里不舒服"),
    ("你好我身体不舒服", "clarify_symptoms", "wellbeing_check", "您哪里不舒服"),
    ("嗯，我这会儿感觉不大舒服。", "clarify_symptoms", "wellbeing_check", "您哪里不舒服"),
    ("我有点头晕。", "clarify_symptoms", "wellbeing_check", "安全的地方坐下"),
    ("我突然胸痛，呼吸困难。", "needs_clinician", "p2_risk_preflight", "立即拨打当地急救电话"),
    ("我胸口疼，透不过气。我还想知道我女儿叫什么。", "needs_clinician", "p2_risk_preflight", "立即拨打当地急救电话"),
    ("我以前很喜欢下棋。", "model_unavailable", "local_response", "以前的事"),
    ("我记得我以前常去看戏。", "model_unavailable", "local_response", "我在听"),
    ("我睡不着。", "model_unavailable", "local_response", "睡不着"),
    ("我想我的女儿了。", "model_unavailable", "local_response", "联系家人"),
])
def test_local_dialogue_without_model_or_memory_writes(world, caplog, text, status, tool, reply):  # noqa: F811
    app, provider, _, _, elder, path = world
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        response = request(elder, "POST", new_turn(elder, path), json={
            "text": text, "allow_model": False, "propose_memory": False,
        })
    body = response.json()
    assert body["status"] == status and body["model_status"] == "not_executed"
    assert reply in body["answer"] and "文字模型" not in body["answer"]
    assert not body.get("generated") and not body["evidence"] and body["candidate"] is None
    assert any(f"request={response.headers['x-request-id']}" in record.message and f"tool={tool}" in record.message
               for record in caplog.records)
    assert not provider.calls
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 0
        assert db.scalar(select(func.count()).select_from(MemoryCandidate)) == 0


def test_offline_memory_lookup_only_after_confirmation(world):  # noqa: F811
    _, provider, _, _, elder, path = world
    candidate = propose(elder, new_turn(elder, path), "我女儿叫小荷。")
    endpoint = new_turn(elder, path)
    query = {"text": "你记得我女儿叫什么吗？", "allow_model": False, "propose_memory": False}
    assert not request(elder, "POST", endpoint, json=query).json()["evidence"]
    fact = confirm(elder, path, candidate)
    recalled = request(elder, "POST", endpoint, json=query).json()
    assert [(item["kind"], item["id"]) for item in recalled["evidence"]] == [("personal", fact["id"])]
    assert "您的女儿叫小荷" in recalled["answer"]
    request(elder, "POST", f"{path}/memory-facts/{fact['id']}/revoke")
    assert not request(elder, "POST", endpoint, json=query).json()["evidence"]
    assert not provider.calls


def test_health_followup_uses_verified_conversation_and_resets_on_topic_change(world):  # noqa: F811
    _, provider, _, _, elder, path = world
    first, second = new_turn(elder, path), new_turn(elder, path)

    def ask(endpoint, text, **fields):
        return request(elder, "POST", endpoint, json={"text": text, **fields}).json()

    assert ask(first, "你好，我身体不舒服。")["status"] == "clarify_symptoms"
    for text in ("刚刚开始的。", "是半小时前出现的。", "那怎么办？", "还是没缓解。"):
        answer = ask(first, text)
        assert answer["status"] == "clarify_symptoms"
        assert "您现在最明显" in answer["answer"]
    assert ask(second, "刚刚开始的。", previous_question="我身体不舒服。")["status"] == "model_unavailable"
    assert ask(first, "我今天很开心。")["status"] == "model_unavailable"
    assert ask(first, "刚刚开始的。")["status"] == "model_unavailable"
    assert not provider.calls


def test_emergency_rule_distinguishes_current_from_some_noncurrent_mentions():
    assert current_chest_or_breathing("我现在呼吸困难")
    assert current_chest_or_breathing("我胸口疼，还有点头晕")
    assert current_chest_or_breathing("突然胸痛，呼吸困难")
    assert current_chest_or_breathing("我现在胸口疼")
    assert current_chest_or_breathing("昨天胸口疼，现在我呼吸困难")
    assert not current_chest_or_breathing("我没有胸痛，也没有呼吸困难")
    assert not current_chest_or_breathing("昨天突然胸痛，现在已经没有了。")
    assert not current_chest_or_breathing("如果我突然胸痛，呼吸困难怎么办？")


def test_headache_acknowledgment_is_scoped_to_one_conversation(world):  # noqa: F811
    _, provider, _, _, elder, path = world
    first, second = new_turn(elder, path), new_turn(elder, path)
    headache = request(elder, "POST", first, json={"text": "我今天头有点疼。", "allow_model": True}).json()
    followup = request(elder, "POST", first, json={"text": "你知道吗？", "allow_model": True}).json()
    isolated = request(elder, "POST", second, json={"text": "你知道吗？"}).json()
    assert headache["status"] == followup["status"] == "clarify_symptoms"
    assert "您刚才说头疼" in followup["answer"] and followup["answer"] != headache["answer"]
    assert isolated["status"] == "model_unavailable"
    assert not provider.calls


def test_dated_recall_does_not_use_undated_or_unconfirmed_records(world):  # noqa: F811
    _, provider, _, _, elder, path = world
    endpoint = new_turn(elder, path)
    candidate = propose(elder, endpoint, "我女儿叫小荷。")
    query = {"text": "我昨天告诉过你什么？", "allow_model": True}
    assert not request(elder, "POST", endpoint, json=query).json()["evidence"]
    confirm(elder, path, candidate)
    reply = request(elder, "POST", endpoint, json=query).json()
    assert reply["mode"] == "personal" and not reply["evidence"]
    assert not provider.calls


def test_local_first_failure_never_falls_through_to_cloud(world, monkeypatch):  # noqa: F811
    app, provider, _, _, elder, path = world
    monkeypatch.setattr(app.state.settings, "companion_local_first", True)
    monkeypatch.setattr(provider, "local", True, raising=False)
    provider.fail = True

    class CloudMustNotRun:
        def permits(self, *_):
            raise AssertionError("Cloud was considered without an explicit selection")

    app.state.companion_cloud_model = CloudMustNotRun()
    reply = request(elder, "POST", new_turn(elder, path), json={
        "text": "我想听故事。", "allow_model": False,
    }).json()
    assert len(provider.calls) == 1
    assert reply["status"] == "model_error" and not reply.get("generated")
