from contextlib import closing
from threading import Event, Thread

import fakeredis
import pytest
from companion_engine import Engine
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from test_p1 import enrolled, invite, make_elder, request

from app.core.config import Settings
from app.core.db import Base
from app.main import create_app
from app.models.entities import AuditLog, ConversationMessage, PersonalMemoryIndex
from app.services.companion_text import TextModelUnavailable
from app.services.personal_memory import extract


class TestModel:
    __test__ = False
    configured = True

    def __init__(self):
        self.calls = []
        self.entered = Event()
        self.release = Event()
        self.block = False
        self.fail = False

    def generate(self, question, evidence, **_options):
        self.calls.append((question, evidence))
        self.entered.set()
        if self.block:
            assert self.release.wait(10)
        if self.fail:
            raise TextModelUnavailable()
        return [item["id"] for item in evidence] if evidence else "测试模型专用输出"


@pytest.fixture
def world(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'business.sqlite3'}",
        jwt_secret="tests-only-configuration-xxxxxxxxxxxx",
        personal_memory_dir=tmp_path / "private",
        companion_diagnostics=True,
    )
    model = TestModel()
    app = create_app(settings, cache=fakeredis.FakeRedis(decode_responses=True), companion_model=model)
    Base.metadata.create_all(app.state.engine)
    def factory():
        return TestClient(app)
    with closing(enrolled(factory)) as owner, closing(enrolled(factory, "elder")) as elder:
        path = f"/elders/{make_elder(owner)}"
        invite(owner, elder, path.split("/")[-1], "self")
        yield app, model, factory, owner, elder, path
    app.state.engine.dispose()


def new_turn(client, path):
    conversation = request(client, "POST", path + "/conversations", 201).json()["id"]
    return f"{path}/conversations/{conversation}/turns"


def propose(client, turn, text):
    result = request(client, "POST", turn, json={"text": text, "propose_memory": True}).json()
    assert result["status"] == "candidate_pending"
    return result["candidate"]


def confirm(client, path, candidate):
    return request(client, "POST", f"{path}/memory-candidates/{candidate['id']}/confirm").json()


def recall(client, path, query, status=200):
    return request(client, "POST", path + "/memory-search", status, json={"query": query}).json()


@pytest.mark.parametrize("text", [
    "我可能以前在学校教书。", "我喜欢扮演老师。", "我女儿叫小芳吗？",
    "我以前用的密码是123456。", "我以前在学校教书，这只是玩笑。", "假如我是老师。",
    "我女儿叫什么", "我女儿叫小芳才怪", "我以前想去学校教书。", "我不记得以前做过什么。",
    "我喜欢听京剧但别帮我记下来。",
    "我昨天没有和家人一起去了公园。", "我昨天和家人一起去了公园不要帮我把这句话保存下来。",
    "我以前在学校教书\n这只是另一段话", "我以前住在１２３４号。",
])
def test_extraction_drops_sensitive_or_uncertain(text):
    assert extract(text, "elder") is None


@pytest.mark.parametrize(("text", "role", "category"), [
    ("我昨天去了公园。", "elder", "家庭故事"),
    ("我妈妈昨天和家人一起去了公园。", "family", "家庭故事"),
    ("我昨天和家人聊天。", "elder", None),
    ("我喜欢花草。", "admin", None),
])
def test_episode_extraction_boundaries(text, role, category):
    candidate = extract(text, role)
    assert (candidate[0] if candidate else None) == category


def test_anima_memory_lifecycle_and_sources(world):
    app, model, _, owner, elder, path = world
    turn = new_turn(elder, path)
    candidate = propose(elder, turn, "我以前在学校教书。")
    assert candidate["source_excerpt"] == "我以前在学校教书。"
    assert candidate["source_at"] and candidate["source_message_id"]
    assert recall(elder, path, "教书") == []
    fact = confirm(elder, path, candidate)
    assert fact["confirmed_at"] and fact["source_excerpt"]
    assert recall(elder, path, "教书")[0]["id"] == fact["id"]
    assert app.state.anima_index.root.is_dir()
    assert len(list(app.state.anima_index.root.glob("*.sqlite3"))) == 1
    reply = request(elder, "POST", turn, json={"text": "我以前在哪里工作？", "allow_model": True}).json()
    assert reply["mode"] == "personal_llm" and reply["evidence"][0]["id"] == fact["id"]
    assert model.calls[0][1][0]["id"] == fact["id"]
    fact_path = f"{path}/memory-facts/{fact['id']}"
    changed = request(elder, "PATCH", fact_path, json={
        "title": "工作经历", "category": "家庭故事", "content": "我以前修理钟表。",
    }).json()
    assert changed["revision"] == 2
    assert recall(elder, path, "教书") == []
    assert recall(elder, path, "钟表")[0]["content"] == "我以前修理钟表。"
    request(elder, "POST", fact_path + "/revoke")
    assert recall(elder, path, "钟表") == []
    assert list(app.state.anima_index.root.iterdir()) == []
    request(elder, "DELETE", fact_path, 204)
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 0
    pending = propose(elder, turn, "我喜欢听京剧。")
    request(elder, "DELETE", f"{path}/memory-candidates/{pending['id']}", 204)
    assert recall(elder, path, "京剧") == []


def test_scoped_share_two_elders_and_workspace(world):
    app, _, factory, owner, elder, path = world
    with closing(enrolled(factory)) as viewer, closing(enrolled(factory, "elder")) as second:
        viewer_relation = invite(owner, viewer, path.split("/")[-1], "viewer")
        other = f"/elders/{make_elder(owner)}"
        other_relation = invite(owner, second, other.split("/")[-1], "self")
        candidate = propose(elder, new_turn(elder, path), "我女儿叫小芳。")
        fact = confirm(elder, path, candidate)
        private = confirm(elder, path, propose(elder, new_turn(elder, path), "我喜欢听京剧。"))
        assert recall(owner, path, "小芳") == []
        assert request(owner, "GET", "/workspace", params={"elder_id": path.split("/")[-1]}).json()["memories"] == []
        shares = f"{path}/memory-facts/{fact['id']}/shares"
        request(owner, "POST", shares, 403, json={"relation_id": viewer_relation})
        request(elder, "POST", shares, 404, json={"relation_id": other_relation})
        request(elder, "POST", shares, 204, json={"relation_id": viewer_relation})
        visible = request(viewer, "GET", path + "/memory-facts").json()["items"]
        assert [item["id"] for item in visible] == [fact["id"]]
        assert visible[0]["source_excerpt"] is None and visible[0]["source_message_id"] is None
        assert [item["id"] for item in recall(viewer, path, "小芳")] == [fact["id"]]
        assert recall(viewer, path, private["content"]) == []
        request(viewer, "PATCH", f"{path}/memory-facts/{fact['id']}", 403, json={
            "title": "伪造", "category": "家庭成员", "content": "伪造",
        })
        assert recall(second, other, "小芳") == []
        recall(second, path, "小芳", 404)
        request(elder, "DELETE", shares + "/" + viewer_relation, 204)
        assert recall(viewer, path, "小芳") == []
        with app.state.sessions() as db:
            assert set(db.scalars(select(AuditLog.action).where(AuditLog.action.like("memory.share.%")))) == {
                "memory.share.grant", "memory.share.revoke",
            }


def test_failed_index_and_provider_are_recoverable(world, monkeypatch):
    app, model, _, _, elder, path = world
    turn = new_turn(elder, path)
    index = app.state.anima_index
    original = index.rebuild

    def disk_failed(*_args):
        raise PermissionError("locked file")

    fact = confirm(elder, path, propose(elder, turn, "我喜欢听京剧。"))
    monkeypatch.setattr(index, "rebuild", disk_failed)
    request(elder, "POST", f"{path}/memory-facts/{fact['id']}/revoke")
    assert list(index.root.glob("*.sqlite3"))
    assert recall(elder, path, "京剧", 503)["error"]["code"] == "memory_index_unavailable"
    with app.state.sessions() as db:
        assert db.scalar(select(PersonalMemoryIndex.dirty))
    monkeypatch.setattr(index, "rebuild", original)
    request(elder, "POST", f"{path}/memory-index/sync")
    assert recall(elder, path, "京剧") == []
    assert list(index.root.iterdir()) == []
    model.fail = True
    result = request(elder, "POST", turn, json={"text": "你好，聊聊天吧", "allow_model": True}).json()
    assert result["status"] == "model_error" and result["evidence"] == []


def test_revision_ends_old_share_and_missing_projection_can_be_rebuilt(world):
    app, _, _, owner, elder, path = world
    turn = new_turn(elder, path)
    fact = confirm(elder, path, propose(elder, turn, "我女儿叫小荷。"))
    confirm(elder, path, propose(elder, turn, "我孙女叫小云。"))
    named = request(elder, "POST", turn, json={"text": "你记得我女儿叫什么吗？"}).json()
    assert [item["id"] for item in named["evidence"]] == [fact["id"]]
    owner_id = next(row["id"] for row in request(elder, "GET", path + "/family").json()["items"]
                    if row["permission"] == "owner")
    route = f"{path}/memory-facts/{fact['id']}"
    request(elder, "POST", route + "/shares", 204, json={"relation_id": owner_id})
    assert recall(owner, path, "小荷")[0]["id"] == fact["id"]
    request(elder, "PATCH", route, json={"title": "女儿", "category": "家庭成员", "content": "女儿叫小岚"})
    assert request(elder, "GET", route + "/shares").json()["relation_ids"] == []
    assert recall(owner, path, "小荷") == [] and recall(owner, path, "小岚") == []
    assert recall(elder, path, "小岚")[0]["id"] == fact["id"]
    with app.state.sessions() as db:
        vault_id = db.get(PersonalMemoryIndex, path.split("/")[-1]).vault_id
    app.state.anima_index.path(vault_id).unlink()
    assert recall(elder, path, "小岚", 503)["error"]["code"] == "memory_index_unavailable"
    assert recall(owner, path, "小岚") == []
    request(elder, "POST", path + "/memory-index/sync")
    assert recall(elder, path, "小岚")[0]["id"] == fact["id"]
    assert recall(owner, path, "小岚") == []


def test_failed_staged_rebuild_preserves_previous_file_and_blocks_stale_results(world, monkeypatch):
    app, _, _, _, elder, path = world
    fact = confirm(elder, path, propose(elder, new_turn(elder, path), "我喜欢听京剧。"))
    index = app.state.anima_index
    original, = index.root.glob("*.sqlite3")
    prior = original.read_bytes()
    def fail_while_writing(*_args, **_kwargs):
        raise OSError("synthetic staging write failure")

    with monkeypatch.context() as patch:
        patch.setattr(Engine, "remember", fail_while_writing)
        request(elder, "PATCH", f"{path}/memory-facts/{fact['id']}", json={
            "title": "音乐偏好", "category": "个人偏好", "content": "我喜欢听越剧。",
        })
        assert original.read_bytes() == prior
        assert not list(index.root.glob(".rebuild-*"))
        assert recall(elder, path, "京剧", 503)["error"]["code"] == "memory_index_unavailable"
    request(elder, "POST", path + "/memory-index/sync")
    assert recall(elder, path, "京剧") == []
    assert recall(elder, path, "越剧")[0]["id"] == fact["id"]


def test_inflight_model_output_discarded_after_revoke(world):
    _, model, _, _, elder, path = world
    turn = new_turn(elder, path)
    fact = confirm(elder, path, propose(elder, turn, "我喜欢听京剧。"))
    model.block = True
    response = []

    def ask():
        response.append(request(elder, "POST", turn, json={"text": "我喜欢听什么？", "allow_model": True}).json())

    pending = Thread(target=ask)
    pending.start()
    try:
        assert model.entered.wait(8)
        request(elder, "POST", f"{path}/memory-facts/{fact['id']}/revoke")
    finally:
        model.release.set()
        pending.join(12)
    assert response[0]["status"] == "memory_changed"
    assert not response[0]["evidence"] and "京剧" not in response[0]["answer"]
    assert response[0]["context"]["reply"]["delivery"] == "fallback"
    assert all(not task["evidence_ids"] for task in response[0]["context"]["tasks"])
    assert recall(elder, path, "京剧") == []


def test_no_consent_means_no_bulk_chat_storage_or_llm(world):
    app, model, _, _, elder, path = world
    turn = new_turn(elder, path)
    assert request(elder, "POST", turn, json={"text": "我女儿叫小芳。"}).json()["status"] == "model_unavailable"
    safety = request(elder, "POST", turn, json={"text": "长者突然说不出话，怎么判断是不是痴呆？", "allow_model": True}).json()
    assert safety["status"] == "needs_clinician"
    assert not model.calls
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 0


def test_mixed_previous_question_is_not_forwarded_to_general_chat(world, monkeypatch):
    _, model, _, _, elder, path = world
    monkeypatch.setattr("app.api.companion.execute", lambda *_args: {"status": "insufficient", "evidence": []})
    result = request(elder, "POST", new_turn(elder, path), json={
        "text": "那能再说具体一点吗？",
        "previous_question": "老人喜欢听什么？认知障碍老人反复提问时如何沟通？",
        "allow_model": True,
    }).json()
    assert result["status"] == "insufficient"
    assert not model.calls


def test_general_chat_passes_actual_question_to_provider(world):
    _, model, _, _, elder, path = world
    question = "请写一句早安问候。"
    result = request(elder, "POST", new_turn(elder, path), json={
        "text": question, "allow_model": True,
    }).json()
    assert result["mode"] == "llm"
    assert model.calls == [(question, [])]


def test_revoking_only_model_scope_discards_inflight_family_reply(world):
    _, model, factory, owner, elder, path = world
    with closing(enrolled(factory)) as family:
        relation_id = invite(owner, family, path.split("/")[-1], "manager")
        fact = confirm(elder, path, propose(elder, new_turn(elder, path), "我喜欢听京剧。"))
        shares = f"{path}/memory-facts/{fact['id']}/shares"
        request(elder, "POST", shares, 204, json={"relation_id": relation_id, "allow_model": True})
        turn = new_turn(family, path)
        model.block = True
        model.fail = True
        response = []

        def ask():
            response.append(request(family, "POST", turn, json={"text": "老人喜欢听什么？", "allow_model": True}).json())

        pending = Thread(target=ask)
        pending.start()
        try:
            assert model.entered.wait(8)
            request(elder, "POST", shares, 204, json={"relation_id": relation_id, "allow_model": False})
        finally:
            model.release.set()
            pending.join(12)
        assert response[0]["status"] == "memory_changed" and response[0]["evidence"] == []
        view = request(family, "POST", turn, json={"text": "老人喜欢听什么？", "allow_model": True}).json()
        assert view["mode"] == "personal" and view["evidence"][0]["id"] == fact["id"]
        assert len(model.calls) == 1


def test_database_error_does_not_return_memory_or_call_model(world, monkeypatch):
    _, model, _, _, elder, path = world
    turn = new_turn(elder, path)
    confirm(elder, path, propose(elder, turn, "我喜欢听京剧。"))

    def fail(*_args):
        raise OperationalError("select", None, OSError("test database failure"))

    monkeypatch.setattr("app.api.companion.lookup", fail)
    failed = request(elder, "POST", turn, 500, json={"text": "我喜欢听什么？", "allow_model": True})
    assert failed.json()["error"]["code"] == "internal_error"
    assert "京剧" not in failed.text and model.calls == []
