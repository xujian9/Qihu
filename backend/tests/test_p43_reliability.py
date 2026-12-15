from contextlib import closing
from threading import Event, Thread

from sqlalchemy import func, select
from test_p1 import enrolled, invite, request
from test_p31_memory import confirm, new_turn, propose, world  # noqa: F401

from app.agents.care_graph import subquestion_results
from app.api.companion import evidence_reply
from app.core.errors import Problem
from app.models.entities import ConversationMessage, MemoryCandidate
from app.rag.citation_rules import query_relations
from app.rag.unified import plan, query_care
from app.services.care_explanation import professional_passage
from app.services.companion_routing import resolve_memory_reference, route
from app.services.companion_text import OpenAICompatibleText


def test_short_sentence_subquestion_is_routed_and_has_stable_identity():
    question = "长辈听话费劲，怎样说短句？用餐时电视干扰注意力，如何布置？"
    care, _, _ = route(question, "companion")
    assert "短句" in care and "用餐" in care
    care, memory, _ = route("我儿子叫什么名字？老人吃饭时容易被电视干扰，怎样安排？", "companion")
    assert "吃饭" in care and "儿子" in memory
    intent = {"id": "i1", "query": "怎样说短句", "evidence_ids": ["public"],
              "support_level": "direct", "retrieval": "complete"}
    need = {"id": "i2", "query": "用餐时怎样减少干扰", "evidence_ids": []}
    reply = {"status": "partial", "evidence": [], "professional_intents": [intent, need, intent]}
    state = {"question": question, "reply": reply, "steps": []}
    results = subquestion_results(state)
    assert [item["status"] for item in results] == ["direct_answer", "insufficient_evidence"]
    assert subquestion_results(state | {"question": "能再讲具体一点吗？"}) == results


def test_reviewed_explanations_require_exact_delivered_sentence_and_fragment():
    quote = "Turn off the TV or radio if they distract the person from eating."
    source = {"id": "diet-5dcf72086a6b840e34e2:7d7f9d7f1d275c4b", "kind": "professional", "text": quote}
    display, records = professional_passage(source, quote)
    assert "如果" in display and records[0]["original_text"] == quote
    assert not professional_passage(source | {"id": "different"}, quote)[1]
    assert not professional_passage(source | {"text": "Make the eating area quiet."}, quote)[1]
    assert not professional_passage(source | {"supported_excerpts": []}, quote)[1]
    assert source["text"] == quote


def test_pronoun_resolution_requires_unique_verified_person():
    assert "女儿" in resolve_memory_reference("那她叫什么？", "你记得我女儿叫什么名字吗？")
    assert resolve_memory_reference("他叫什么？", "你记得我女儿叫什么名字吗？") == "他叫什么？"
    assert resolve_memory_reference("她叫什么？", "") == "她叫什么？"


def test_rehearsal_routing_followup_dialect_memory_and_cure_guard():
    first = "和记忆力下降的长辈沟通时，怎样把话拆短讲清楚？平时安排吃饭环境怎么减少分心？"
    care, _, _ = route(first, "companion")
    assert "拆短" in care and "吃饭" in care
    followup_care, _, is_follow = route("这两件事能分别给点更具体的照护做法吗？", "companion", previous=first)
    assert is_follow and "拆短" in followup_care and "吃饭" in followup_care
    control_care, control_mem, _ = route("老邻居写春联特别工整，大家说话也都简短利落。", "companion")
    assert not control_care and not control_mem
    dialect_care, _, _ = route("阿婆平时吃饭不专心，开着电视很容易分神，怎么收拾餐桌比较好呀？", "companion")
    assert "吃饭" in dialect_care
    _, pronoun_mem, _ = route("今天真想念我外孙女，你还记得她叫什么吗？", "companion")
    assert "外孙女" in pronoun_mem and "叫什么" in pronoun_mem
    from app.rag.retrieve import UNSUPPORTED_CURE_CLAIM
    assert UNSUPPORTED_CURE_CLAIM.search("戴磁疗项链能把阿尔茨海默病彻底治好吗？")


def test_same_conversation_rejects_overlap_and_releases_after_reply(world):  # noqa: F811
    _, model, _, _, elder, path = world
    turn = new_turn(elder, path)
    model.block = True
    results = []
    worker = Thread(target=lambda: results.append(request(
        elder, "POST", turn, json={"text": "你好", "allow_model": True},
    ).json()))
    worker.start()
    try:
        assert model.entered.wait(5)
        response = request(elder, "POST", turn, 409, json={"text": "你好", "allow_model": True}).json()
        assert response["error"]["code"] == "turn_in_progress"
        urgent = request(elder, "POST", turn, json={"text": "你好", "speech": {
            "original": "我突然胸痛，呼吸困难。", "language": "zh-CN", "confirmed": False, "source": "server",
        }}).json()
        assert urgent["status"] == "needs_clinician" and not urgent["evidence"]
        context = urgent["context"]
        task, = context["tasks"]
        assert context["safety"] == "blocked" and task["intent"] == "safety"
        assert task["request_event_ids"] == [context["perception_events"][0]["event_id"]]
        assert len(model.calls) == 1
    finally:
        model.release.set()
        worker.join(8)
    assert len(results) == 1
    assert request(elder, "POST", turn, json={"text": "你好"}).json()["model_status"] == "not_executed"


def test_same_pending_memory_submission_is_idempotent(world):  # noqa: F811
    app, _, _, _, elder, path = world
    turn = new_turn(elder, path)
    first = propose(elder, turn, "我喜欢听京剧。")
    assert propose(elder, turn, "我喜欢听京剧。")["id"] == first["id"]
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(MemoryCandidate)) == 1
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 1


def test_rag_storage_failure_returns_no_invented_evidence(world, monkeypatch):  # noqa: F811
    _, _, _, _, elder, path = world

    def unavailable(*_args, **_kwargs):
        raise Problem(503, "rag_unavailable", "isolated test")

    monkeypatch.setattr("app.api.companion.execute", unavailable)
    result = request(elder, "POST", new_turn(elder, path), json={
        "text": "认知障碍老人反复提问怎么办？",
    }).json()
    assert result["status"] == "insufficient" and not result["evidence"]
    assert "暂不可用" in result["answer"]


def test_mixed_local_reply_retains_professional_evidence_during_revocation(world, monkeypatch):  # noqa: F811
    app, _, _, owner, elder, path = world
    app.state.companion_model = OpenAICompatibleText(app.state.settings)
    fact = confirm(elder, path, propose(elder, new_turn(elder, path), "我喜欢听京剧。"))
    relation = next(item["id"] for item in request(elder, "GET", path + "/family").json()["items"]
                    if item["permission"] == "owner")
    shares = f"{path}/memory-facts/{fact['id']}/shares"
    request(elder, "POST", shares, 204, json={"relation_id": relation})
    involved, release = Event(), Event()
    evidence = {"id": "care-fixture", "title": "测试来源", "text": "测试专用照护证据。",
                "file": "fixture.pdf", "page": 2, "locator": "PDF 第 2 页",
                "source_url": "https://example.org/fixture", "license_url": "", "document_id": "fixture"}

    def retrieve(*_args, **_kwargs):
        involved.set()
        assert release.wait(7)
        return {"status": "answered", "evidence": [evidence]}

    monkeypatch.setattr("app.api.companion.execute", retrieve)
    results = []
    turn = new_turn(owner, path)
    worker = Thread(target=lambda: results.append(request(owner, "POST", turn, json={
        "text": "老人喜欢听什么？另外认知障碍老人反复提问时怎么沟通？",
    }).json()))
    worker.start()
    try:
        assert involved.wait(5)
        request(elder, "DELETE", shares + "/" + relation, 204)
    finally:
        release.set()
        worker.join(8)
    result, = results
    assert result["status"] == "partial"
    assert [item["id"] for item in result["evidence"]] == ["care-fixture"]
    assert "京剧" not in result["answer"]


def test_followup_can_focus_one_side_of_mixed_conversation():
    previous = "老人喜欢听什么？另外认知障碍老人反复提问时怎么沟通？"
    assert route("那刚才的记忆呢？", "companion", previous) == ("", "老人喜欢听什么", True)
    assert route("只说照护建议那部分。", "companion", previous) == ("认知障碍老人反复提问时怎么沟通", "", True)


def test_exactly_duplicate_intents_are_executed_once():
    explicit = {"query": "怎样建立如厕规律", "corpus": "caregiving_guides", "category": None}
    assert plan(explicit["query"], "all", None, (explicit, explicit)) == [explicit]
    assert len(plan("怎样建立如厕规律；怎样建立如厕规律？", "all", None)) == 1


def test_conflicting_source_fragment_is_not_cited(monkeypatch):
    first = {"id": "shared", "text": "测试文字一", "source_url": "https://example.org/test", "locator": "1",
             "jurisdiction": "", "file": "test.txt", "page": None, "license_url": ""}
    second = first | {"text": "测试文字二"}
    distinct = first | {"id": "second", "locator": "2"}
    intents = ({"query": "第一项", "corpus": "caregiving_guides"}, {"query": "第二项", "corpus": "communication"})

    def outcome(part, *_args, **_kwargs):
        ranked = [first, second] if part["query"] == "第一项" else [distinct]
        return ranked, ranked, {"status": "answered", "evidence": ranked[:1], "notice": ""}, []

    monkeypatch.setattr("app.rag.unified.retrieve_part", outcome)
    result = query_care("两项问题", "all", None, None, None, explicit=intents)
    assert result["status"] == "partial"
    assert "核对原始资料" in result["notice"]
    assert result["intents"][0]["selection"]["basis"] == "source_conflict"
    assert [item["id"] for item in result["evidence"]] == ["second"]


def test_trace_is_omitted_when_server_diagnostics_are_disabled(world):  # noqa: F811
    app, _, _, owner, _, path = world
    app.state.settings.companion_diagnostics = False
    result = request(owner, "POST", new_turn(owner, path), json={"text": "你好"}).json()
    assert "agent_trace" not in result


def test_three_followups_and_fresh_conversation(world):  # noqa: F811
    app, _, factory, owner, elder, path = world
    app.state.companion_model = OpenAICompatibleText(app.state.settings)
    with closing(enrolled(factory)) as family:
        relation = invite(owner, family, path.rsplit("/", 1)[-1], "manager")
        fact = confirm(elder, path, propose(elder, new_turn(elder, path), "我喜欢听京剧。"))
        request(elder, "POST", f"{path}/memory-facts/{fact['id']}/shares", 204, json={"relation_id": relation})
        address = new_turn(family, path)
        for question in ("老人喜欢听什么？", "那可以具体点吗？", "那能再说一点吗？", "那还可以补充吗？"):
            result = request(family, "POST", address, json={"text": question}).json()
            assert [row["id"] for row in result["evidence"]] == [fact["id"]]
        assert not request(family, "POST", new_turn(family, path), json={"text": "那可以具体点吗？"}).json()["evidence"]
        request(elder, "POST", f"{path}/memory-facts/{fact['id']}/revoke")
        assert not request(family, "POST", address, json={"text": "那可以再说说吗？"}).json()["evidence"]


def test_display_bindings_survive_elder_limit_and_cover_partial():
    intents = [
        {"id": "i1", "corpus": "nutrition_sleep", "evidence_status": "supported", "evidence_ids": ["a"]},
        {"id": "i2", "corpus": "safety_guides", "evidence_status": "supported", "evidence_ids": ["b"]},
    ]
    rows = [
        {"id": key, "kind": "professional", "text": excerpt}
        for key, excerpt in zip("abc", ("虚构证据甲。", "虚构证据乙。", "额外候选丙。"), strict=True)
    ]
    complete = evidence_reply({}, "professional", rows, [], "elder", intents)
    assert complete["status"] == "ok"
    assert [row["id"] for row in complete["evidence"]] == ["a", "b"]
    assert complete["answer"] == "您可以参考这条照护资料：虚构证据甲。\n\n您可以参考这条照护资料：虚构证据乙。"
    partial = evidence_reply({}, "professional", rows[:1], [], "elder", intents)
    assert partial["status"] == "partial"
    assert partial["professional_intents"][1]["evidence_status"] == "missing_evidence"
    assert partial["answer"] == "您可以参考这条照护资料：虚构证据甲。\n\n部分专业问题缺少足够证据。"
    assert evidence_reply({}, "professional", [], [], "elder", intents)["evidence_status"] == "insufficient_evidence"


def test_elder_reply_uses_second_person_and_keeps_original_evidence():
    fact = {"id": "m", "kind": "personal", "text": "老人喜欢听京剧"}
    professional = {"id": "p", "kind": "professional", "text": "照护者可以耐心回应老人。"}
    reply = evidence_reply({}, "mixed", [fact, professional], [], "elder", [])
    assert reply["answer"] == "您喜欢听京剧\n\n您可以参考这条照护资料：照护者可以耐心回应老人。"
    assert reply["evidence"] == [fact, professional]
    assert evidence_reply({}, "personal", [fact], [], "family", [])["evidence"][0]["text"] == "老人喜欢听京剧"


def test_unrelated_dementia_text_does_not_support_specific_predictor():
    for query in ("特定星座可以预测痴呆发展阶段吗？", "能依据出生星座预测认知障碍病程吗？", "属相能决定痴呆阶段吗？"):
        (rule,) = query_relations(query, "all")
        assert not rule.supports("痴呆有不同阶段，进程因人而异。")
        assert not rule.supports("认知障碍病程难以预测。活动讨论卡里印有十二星座。")


def test_explicit_new_conversation_topic_does_not_inherit_private_evidence():
    previous = "老人喜欢听什么？"
    assert route("那还可以多说一点吗？", "companion", previous)[1] == "老人喜欢听什么"
    assert route("那具体点呢？", "companion", previous)[1] == "老人喜欢听什么"
    assert route("那今天我们聊聊天气吧。", "companion", previous) == ("", "", False)
    assert route("那能帮我想一个晚安祝福吗？", "companion", previous) == ("", "", False)
