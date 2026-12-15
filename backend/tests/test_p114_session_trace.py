from redis.exceptions import ConnectionError
from test_p1 import make_elder, request
from test_p31_memory import confirm, new_turn, propose
from test_p31_memory import world as world

from app.services import session_trace


def history(turn):
    return turn.removesuffix("/turns") + "/traces"


def test_catalog_before_new_turn_lists_only_own_conversations_for_the_selected_elder(world):
    _, _, _, owner, elder, path = world
    older = new_turn(elder, path).split("/")[-2]
    latest = new_turn(elder, path).split("/")[-2]
    family = new_turn(owner, path).split("/")[-2]
    other_path = f"/elders/{make_elder(owner)}"
    other = new_turn(owner, other_path).split("/")[-2]

    endpoint = path + "/conversations"
    page = request(elder, "GET", endpoint, params={"size": 1})
    assert page.headers["Cache-Control"] == "private, no-store"
    assert page.json()["total"] == 2
    assert [row["id"] for row in page.json()["items"]] == [latest]
    assert set(page.json()["items"][0]) == {"id", "created_at"}
    second = request(elder, "GET", endpoint, params={"size": 1, "page": 2}).json()
    assert [row["id"] for row in second["items"]] == [older]
    assert [row["id"] for row in request(owner, "GET", endpoint).json()["items"]] == [family]
    assert [row["id"] for row in request(owner, "GET", other_path + "/conversations").json()["items"]] == [other]
    request(elder, "GET", other_path + "/conversations", 404)
    assert request(elder, "GET", f"{endpoint}/{older}/traces").json() == {"items": [], "next_cursor": None}


def test_session_pagination_ignores_newer_turns_and_rejects_other_accounts(world):
    _, _, _, owner, elder, path = world
    turn = new_turn(elder, path)
    endpoint = history(turn)
    ids = [request(elder, "POST", turn, json={"text": "聊聊今天的天气吧。"}).headers["X-Request-Id"]
           for _ in range(3)]
    first = request(elder, "GET", endpoint, params={"size": 2})
    assert first.headers["Cache-Control"] == "private, no-store"
    page = first.json()
    assert [entry["id"] for entry in page["items"]] == ids[:0:-1]
    request(elder, "POST", turn, json={"text": "聊聊午后的天气吧。"})
    older = request(elder, "GET", endpoint, params={"size": 2, "cursor": page["next_cursor"]}).json()
    assert [entry["id"] for entry in older["items"]] == ids[:1]
    assert older["next_cursor"] is None
    request(owner, "GET", endpoint, 404)
    another = make_elder(owner)
    request(owner, "GET", endpoint.replace(path, f"/elders/{another}"), 404)
    request(elder, "GET", endpoint, 422, params={"size": 31})
    request(elder, "GET", endpoint, 422, params={"cursor": "other-session"})


def test_history_rechecks_memory_share_and_never_revives_pre_revocation_ids(world):
    app, _, _, owner, elder, path = world
    fact = confirm(elder, path, propose(elder, new_turn(elder, path), "我喜欢听京剧。"))
    relation = next(row["id"] for row in request(elder, "GET", path + "/family").json()["items"]
                    if row["linked"] and row["permission"] == "owner")
    shares = f"{path}/memory-facts/{fact['id']}/shares"
    request(elder, "POST", shares, 204, json={"relation_id": relation})
    turn = new_turn(owner, path)
    endpoint = history(turn)
    question = "老人喜欢听什么？"
    answered = request(owner, "POST", turn, json={"text": question}).json()
    assert answered["evidence"][0]["id"] == fact["id"]
    visible = request(owner, "GET", endpoint).json()["items"][0]
    assert visible["tasks"][0]["evidence_ids"] == [fact["id"]]
    keys = list(app.state.cache.scan_iter(match="qihu:session-trace:v1:*"))
    stored = "\n".join(value for key in keys for value in app.state.cache.zrange(key, 0, -1))
    assert "京剧" not in stored and question not in stored
    assert "\\u4eac\\u5267" not in stored and '"answer"' not in stored and '"original"' not in stored
    request(elder, "DELETE", shares + f"/{relation}", 204)
    redacted = request(owner, "GET", endpoint).json()["items"][0]
    assert redacted["authorization"] == "changed"
    assert redacted["tasks"][0]["status"] == "restricted" and not redacted["tasks"][0]["evidence_ids"]
    assert all(step["status"] == "restricted" for step in redacted["steps"] if step["agent"] == "memory")
    assert fact["id"] not in request(owner, "GET", endpoint).text
    request(elder, "POST", shares, 204, json={"relation_id": relation})
    assert fact["id"] not in request(owner, "GET", endpoint).text
    request(owner, "POST", turn, json={"text": question})
    rows = request(owner, "GET", endpoint).json()["items"]
    assert rows[0]["tasks"][0]["evidence_ids"] == [fact["id"]] and not rows[1]["tasks"][0]["evidence_ids"]


def test_cutoff_and_limit_are_applied_independently_of_active_session_ttl(world, monkeypatch):
    app, _, _, _, elder, path = world
    monkeypatch.setattr(session_trace, "MAX_HISTORY", 2)
    clock = iter([1_800_000_000_000_000_000 + i * 1_000_000_000 for i in range(4)])
    monkeypatch.setattr(session_trace, "time_ns", lambda: next(clock))
    turn = new_turn(elder, path)
    for _ in range(3):
        request(elder, "POST", turn, json={"text": "你好。"})
    assert len(request(elder, "GET", history(turn)).json()["items"]) == 2
    key, = app.state.cache.scan_iter(match="qihu:session-trace:v1:*")
    assert app.state.cache.zcard(key) == 2
    assert 0 < app.state.cache.ttl(key) <= session_trace.RETENTION_SECONDS
    monkeypatch.setattr(session_trace, "time_ns", lambda: 1_900_000_000_000_000_000)
    assert request(elder, "GET", history(turn)).json() == {"items": [], "next_cursor": None}


def test_unavailable_model_is_recorded_and_trace_storage_failure_never_blocks_reply(world, monkeypatch):
    app, model, _, _, elder, path = world
    turn = new_turn(elder, path)
    model.fail = True
    response = request(elder, "POST", turn, json={"text": "请写句问候。", "allow_model": True}).json()
    assert response["status"] == "model_error"
    history_item, = request(elder, "GET", history(turn)).json()["items"]
    assert history_item["delivery"] == "fallback" and "model_error" in history_item["errors"]

    def fail(*_args, **_kwargs):
        raise ConnectionError("local trace failure detail must remain private")

    monkeypatch.setattr(session_trace, "_project", fail)
    assert request(elder, "POST", turn, json={"text": "你好。"}).json()["answer"]
    assert len(request(elder, "GET", history(turn)).json()["items"]) == 1
    monkeypatch.setattr(app.state.cache, "zrevrangebylex", fail)
    error = request(elder, "GET", history(turn), 503).json()["error"]
    assert error["code"] == "session_unavailable" and "failure detail" not in error["message"]


def test_rag_timeout_trace_preserves_safe_fallback_and_has_no_citations(world, monkeypatch):
    _, _, _, _, elder, path = world

    def timeout(*_args):
        raise TimeoutError("private adapter details")

    monkeypatch.setattr("app.agents.care_graph.bounded_retrieval", timeout)
    turn = new_turn(elder, path)
    response = request(elder, "POST", turn, json={"text": "认知障碍老人反复提问怎么办？"}).json()
    assert response["status"] == "insufficient" and not response["evidence"]
    saved = request(elder, "GET", history(turn))
    item, = saved.json()["items"]
    assert item["errors"] == ["timeout"] and "private adapter details" not in saved.text
    assert {"agent": "care", "tool": "p2_retrieval", "status": "timeout"} in item["steps"]
    assert all(not task["evidence_ids"] for task in item["tasks"])
