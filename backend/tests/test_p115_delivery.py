import logging

import pytest
from sqlalchemy.exc import OperationalError
from test_p1 import request
from test_p31_memory import confirm, new_turn, propose
from test_p31_memory import world as world

from app.rag.query_work import TurnCancelled


@pytest.mark.parametrize(("failure", "code"), [
    (TimeoutError("private schedule detail"), "timeout"),
    (OperationalError(None, None, RuntimeError("private schedule detail")), "unavailable"),
])
def test_plan_failure_preserves_authorized_memory_and_traces_only_the_failed_task(world, monkeypatch, failure, code):
    _, _, _, _, elder, path = world
    turn = new_turn(elder, path)
    fact = confirm(elder, path, propose(elder, turn, "我喜欢听京剧。"))

    def fail(*_args, **_kwargs):
        raise failure

    monkeypatch.setattr("app.api.companion.today_rows", fail)
    response = request(elder, "POST", turn, json={"text": "你记得我喜欢听什么吗？今天有什么活动安排？"})
    reply = response.json()
    assert "京剧" in reply["answer"] and "暂时查不到" in reply["answer"]
    assert "private schedule detail" not in response.text
    assert reply["context"]["plan"]["status"] == "unavailable" and not reply["context"]["plan"]["items"]
    tasks = {task["intent"]: task for task in reply["context"]["tasks"]}
    assert tasks["memory"]["evidence_ids"] == [fact["id"]]
    assert tasks["plan"]["status"] == "insufficient_evidence" and not tasks["plan"]["plan_item_ids"]
    saved = request(elder, "GET", turn.removesuffix("/turns") + "/traces").json()["items"][0]
    assert saved["id"] == response.headers["X-Request-Id"] and code in saved["errors"]
    assert {"agent": "care_plan", "tool": "read_today", "status": code} in saved["steps"]


def test_cancelled_agent_turn_keeps_sanitized_diagnostic_and_releases_conversation(world, monkeypatch, caplog):
    _, _, _, _, elder, path = world
    turn = new_turn(elder, path)

    def cancelled(*_args):
        raise TurnCancelled()

    monkeypatch.setattr("app.agents.care_graph.bounded_retrieval", cancelled)
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        response = request(elder, "POST", turn, 499, json={"text": "认知障碍老人反复提问怎么办？"})
    request_id = response.headers["X-Request-Id"]
    assert f"care turn cancelled request={request_id} stage=agent_graph" in caplog.text
    assert "反复提问" not in caplog.text and not response.content
    history = turn.removesuffix("/turns") + "/traces"
    assert not request(elder, "GET", history).json()["items"]
    assert request(elder, "POST", turn, json={"text": "你好。"}).json()["answer"]
    assert len(request(elder, "GET", history).json()["items"]) == 1


def test_unexpected_graph_failure_reports_request_id_without_exception_text(world, monkeypatch, caplog):
    _, _, _, _, elder, path = world
    turn = new_turn(elder, path)

    def fail(*_args, **_kwargs):
        raise RuntimeError("private model error detail")

    monkeypatch.setattr("app.api.companion.run_graph", fail)
    response = request(elder, "POST", turn, 500, json={"text": "你好。"})
    request_id = response.headers["X-Request-Id"]
    assert f"request failure id={request_id} stage=agent_graph type=RuntimeError" in caplog.text
    assert response.json()["error"]["code"] == "internal_error"
    assert "private model error detail" not in caplog.text + response.text
    assert not request(elder, "GET", turn.removesuffix("/turns") + "/traces").json()["items"]
