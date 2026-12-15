import os

import pytest
from test_p1 import request
from test_p31_memory import confirm, new_turn, propose, world  # noqa: F401

from app.rag.citation_rules import query_relations
from app.services.companion_quality import STORY_CONTEXT

EARLY = "阿尔茨海默病早期一般有哪些表现？"
TOILET = "认知障碍长者找不到厕所，家里可以怎么用标记提醒？"


def test_direct_evidence_requires_requested_relation_in_same_sentence():
    early, = query_relations(EARLY, "all")
    sign, = query_relations(TOILET, "all")
    assert not early.supports("Alzheimer’s disease in early stages may require less caregiving. Memory loss is common.")
    assert not sign.supports("Keep the bathroom floor dry and install grab rails.")
    assert sign.supports("put a sign on the toilet door – pictures and words work well")


@pytest.mark.skipif(not os.getenv("QIHU_P27_RAG_TEST"), reason="requires isolated P2 index")
def test_topic_candidates_are_not_cited_as_direct_answers(world):  # noqa: F811
    _, _, _, _, elder, path = world
    early = request(elder, "POST", new_turn(elder, path), json={"text": EARLY}).json()
    assert early["status"] == "insufficient"
    assert not early["evidence"]
    mixed = request(elder, "POST", new_turn(elder, path), json={"text": "怎样说短句？" + TOILET}).json()
    assert len(mixed["subquestions"]) == 2
    tasks = {item["id"]: item for item in mixed["subquestions"]}
    for item in mixed["professional_explanations"]:
        assert all(item["evidence_id"] in tasks[key]["evidence_ids"] for key in item["subquestion_ids"])
    assert any(item["status"] == "direct_answer" for item in tasks.values())
    assert "safe-30286b75c7674e9cbd64:0d4221c8bc3194e7" not in {item["id"] for item in mixed["evidence"]}
    repeated_questions = request(elder, "POST", new_turn(elder, path), json={
        "text": "照护时怎样说短句？长辈反复提问怎么办？",
    }).json()
    assert len(repeated_questions["subquestions"]) == 2
    assert {item["intent"] for item in repeated_questions["subquestions"]} == {"professional"}
    assert all(item["status"] == "direct_answer" and item["evidence_ids"] for item in repeated_questions["subquestions"])


def test_story_context_rejects_repeat_and_is_separate_from_confirmed_memory(world, monkeypatch):  # noqa: F811
    _, model, _, _, elder, path = world
    monkeypatch.setattr(model, "local", True, raising=False)
    passages = iter(["从前，有一只叫阿满的小乌龟，它在树林里找帽子。",
                     "阿满在小桥边见到一片荷叶，便把它顶在头上。",
                     "阿满在小桥边见到一片荷叶，便把它顶在头上。",
                     "可以从喜欢的花说起。"])
    sent = []

    def generate(_text, _evidence, **options):
        sent.append(options["previous_question"])
        return next(passages)

    monkeypatch.setattr(model, "generate", generate)
    confirmed = confirm(elder, path, propose(elder, new_turn(elder, path), "我女儿叫小羽。"))
    endpoint = new_turn(elder, path)

    def ask(question):
        return request(elder, "POST", endpoint, json={"text": question, "allow_model": True}).json()

    assert ask("请编一个小故事，主角叫阿满。")["generated"]
    assert ask("继续聊。")["generated"]
    assert sent[-1].startswith(STORY_CONTEXT)
    assert ask("继续讲刚才的故事。")["model_error"] == "repeated_reply"
    character = ask("刚才故事里叫什么名字？")
    assert "阿满" in character["answer"] and not character["evidence"]
    assert confirmed["id"] not in {item["id"] for item in character["evidence"]}
    assert ask("刚才说错了，聊聊养花。")["generated"] and not sent[-1]
    assert "阿满" not in ask("刚才故事里叫什么名字？")["answer"]


def test_story_correction_replaces_fiction_context_without_guessing(world, monkeypatch):  # noqa: F811
    _, model, _, _, elder, path = world
    monkeypatch.setattr(model, "local", True, raising=False)
    prompts = []

    def generate(_text, _evidence, **options):
        prompts.append(options["previous_question"])
        if options["previous_question"]:
            return "小兔子跑过小桥，捡起了一片红叶。"
        return "从前，有一只叫阿满的松鼠。"

    monkeypatch.setattr(model, "generate", generate)
    endpoint = new_turn(elder, path)

    def ask(text):
        return request(elder, "POST", endpoint, json={
            "text": text, "previous_question": "话题：虚构故事", "allow_model": True,
        }).json()

    assert ask("它后来去了哪里？")["status"] == "bounded_reply"
    assert not prompts
    assert ask("讲个小故事，主角叫阿满。")["generated"]
    changed = ask("我说错了，主角改成小兔子。")
    assert changed["status"] == "story_corrected" and "小兔子" in changed["answer"] and not changed["evidence"]
    assert len(prompts) == 1
    assert ask("它后来去了哪里？")["generated"]
    assert prompts[-1].startswith(STORY_CONTEXT) and "小兔子" in prompts[-1] and "阿满" not in prompts[-1]
    assert "小兔子" in ask("刚才故事里叫什么名字？")["answer"]
