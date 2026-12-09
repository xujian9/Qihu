import logging
import os
from contextlib import closing
from threading import Event

import pytest
from test_p1 import enrolled, invite, request
from test_p31_memory import confirm, new_turn, propose, world  # noqa: F401

from app.core.errors import Problem
from app.services.companion_routing import route
from app.services.companion_text import OpenAICompatibleText

QUESTION = "认知障碍老人反复提问时，照护者应该如何回应？"


def execute_turn(client, turn, question, **fields):
    return request(client, "POST", turn, json={"text": question, **fields}).json()


def trace(result):
    entries = result["agent_trace"]["steps"]
    assert all(item["elapsed_ms"] >= 0 for item in entries)
    return [(item["agent"], item["tool"]) for item in entries]


@pytest.mark.skipif(not os.getenv("QIHU_P27_RAG_TEST"), reason="requires isolated P2 index")
def test_real_p2_anima_and_two_agents(world, monkeypatch, caplog):  # noqa: F811
    app, _, factory, owner, elder, path = world
    app.state.companion_model = OpenAICompatibleText(app.state.settings)
    account_id = path.split("/")[-1]
    with closing(enrolled(factory)) as family:
        relation = invite(owner, family, account_id, "manager")
        facts_view = new_turn(family, path)
        candidate = propose(elder, new_turn(elder, path), "我喜欢听京剧。")
        assert not execute_turn(family, facts_view, "老人喜欢听什么？")["evidence"]
        fact = confirm(elder, path, candidate)
        request(elder, "POST", f"{path}/memory-facts/{fact['id']}/shares", 204, json={"relation_id": relation})

        def external(*_args, **_kwargs):
            pytest.fail("Cloud-off request must not leave the service")

        monkeypatch.setattr("app.services.companion_text.httpx.post", external)
        cases = (
            ("ordinary", "你好呀", ["safety", "companion", "safety"], "model_unavailable"),
            ("memory", "老人喜欢听什么？", ["safety", "memory", "companion", "safety"], "ok"),
            ("professional", QUESTION, ["safety", "care", "companion", "safety"], "ok"),
            ("combined", "老人喜欢听什么？" + QUESTION, ["safety", "memory", "care", "companion", "safety"], "ok"),
            ("risk", "老人刚刚突然说不出话。", ["safety"], "needs_clinician"),
            ("insufficient", "痴呆与火星尘土之间有确定因果吗？", ["safety", "care", "companion", "safety"], "insufficient"),
        )
        results = {}
        with caplog.at_level(logging.INFO, logger="uvicorn.error"):
            for name, query, agents, status in cases:
                result = execute_turn(family, facts_view, query, allow_model=True)
                assert [agent for agent, _ in trace(result)] == agents
                assert result["status"] == status and result["model_status"] == "not_executed"
                assert not result.get("model")
                results[name] = result
                print(name, [(t["agent"], t["tool"], t["status"], t["elapsed_ms"]) for t in result["agent_trace"]["steps"]],
                      result["status"], [item["kind"] for item in result["evidence"]])
        assert "京剧" not in caplog.text and QUESTION not in caplog.text
        assert results["memory"]["evidence"][0]["id"] == fact["id"]
        evidence = results["combined"]["evidence"]
        assert {item["kind"] for item in evidence} == {"personal", "professional"}
        professional = next(item for item in evidence if item["kind"] == "professional")
        original = request(family, "GET", "/knowledge/documents/" + professional["document_id"]).json()
        assert professional["locator"] and professional["source_url"] == original["source_url"]
        assert professional["page"] in original["admitted_pages"]
        print("citation", professional["id"], professional["file"], professional["page"], professional["source_url"])
        followup = execute_turn(family, facts_view, "那可以说具体些吗？", previous_question="老人喜欢听什么？" + QUESTION)
        assert {item["kind"] for item in followup["evidence"]} == {"personal", "professional"}
        elder_turn = execute_turn(elder, new_turn(elder, path), "我喜欢听什么？")
        assert "agent_trace" not in elder_turn
        other = request(family, "POST", "/elders", 201, json={"display_name": "另一位虚构老人"}).json()
        other_path = f"/elders/{other['id']}"
        assert not execute_turn(family, new_turn(family, other_path), "老人喜欢听什么？")["evidence"]
        request(elder, "POST", new_turn(family, other_path), 404, json={"text": "老人喜欢听什么？"})
        request(family, "POST", new_turn(elder, path), 404, json={"text": "老人喜欢听什么？"})
        request(elder, "POST", f"{path}/memory-facts/{fact['id']}/revoke")
        assert not execute_turn(family, facts_view, "老人喜欢听什么？")["evidence"]


def test_tool_timeouts_fail_open_only_for_other_grounded_tool(world, monkeypatch):  # noqa: F811
    app, _, _, family, elder, path = world
    app.state.companion_model = OpenAICompatibleText(app.state.settings)
    fact = confirm(elder, path, propose(elder, new_turn(elder, path), "我喜欢听京剧。"))
    relation = next(x["id"] for x in request(elder, "GET", path + "/family").json()["items"] if x["permission"] == "owner")
    request(elder, "POST", f"{path}/memory-facts/{fact['id']}/shares", 204, json={"relation_id": relation})
    turn = new_turn(family, path)
    release = Event()
    monkeypatch.setattr("app.agents.care_graph.CARE_TIMEOUT_SECONDS", 0.02)

    def wait(*_args):
        release.wait(2)
        return {"status": "insufficient", "evidence": []}

    monkeypatch.setattr("app.api.companion.execute", wait)
    try:
        result = execute_turn(family, turn, "老人喜欢听什么？" + QUESTION)
    finally:
        release.set()
    assert result["status"] == "partial"
    assert [item["kind"] for item in result["evidence"]] == ["personal"]
    assert next(item for item in result["agent_trace"]["steps"] if item["agent"] == "care")["status"] == "timeout"

    def unavailable(*_args):
        raise Problem(503, "memory_index_unavailable", "fixture failure")

    monkeypatch.setattr("app.api.companion.lookup", unavailable)
    result = execute_turn(family, turn, "老人喜欢听什么？")
    assert result["status"] == "insufficient" and result["evidence"] == []
    assert result["agent_trace"]["steps"][1]["status"] == "unavailable"


def test_safety_blocks_unsupported_answer_from_test_provider(world, monkeypatch):  # noqa: F811
    _, model, _, family, _, path = world
    monkeypatch.setattr(model, "generate", lambda *_args, **_kwargs: "建议直接停药。")
    result = execute_turn(family, new_turn(family, path), "你好呀", allow_model=True)
    assert result["status"] == "needs_clinician" and "停药" not in result["answer"]
    assert trace(result)[-1] == ("safety", "response_boundary")
    assert result["agent_trace"]["steps"][-1]["status"] == "blocked"


def test_professional_terms_do_not_turn_ordinary_conversation_into_retrieval():
    for question in ("营养支持应注意什么？", "如何帮助老人饮水？", "居家安全怎么检查？", "认知评估是什么？"):
        assert route(question, "auto")[0]
    assert not route("晚上好，聊聊天吧", "auto")[0]
