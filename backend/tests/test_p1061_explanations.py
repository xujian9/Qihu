import os

import pytest
from test_p1 import request
from test_p31_memory import new_turn, world  # noqa: F401

from app.services.care_explanation import PENDING_NOTICE, professional_passage
from app.services.care_explanation_drafts import DRAFTS
from app.services.grounded_reply import checked_claims

QUERIES = [
    ("medical_knowledge", "认知障碍与正常老化有何区别？", "med-", "pending_review"),
    ("caregiving_guides", "认知障碍老人拒绝洗澡怎么办？", "care-", "pending_review"),
    ("communication_guides", "长辈听话费劲，怎样说短句？", "comm-", "reviewed"),
    ("safety_guides", "如何减少老人家中跌倒风险？", "safe-", "pending_review"),
    ("nutrition_sleep", "用餐时电视干扰注意力，如何布置？", "diet-", "reviewed"),
    ("caregiver_support", "照护任务多，家属如何分担照护任务？", "support-", None),
]


def test_model_cannot_publish_draft_or_make_up_translation():
    key, choices = next(iter(DRAFTS.items()))
    original, draft = next(iter(choices.items()))
    source = {"id": key, "kind": "professional", "text": original, "source_url": "https://example.invalid/source"}
    assert checked_claims({"claims": [{"evidence_id": key, "quote": original, "text": draft}]}, [source], []) is None
    passage, rows = professional_passage(source, original)
    assert passage == PENDING_NOTICE and rows[0]["text"] is None
    assert rows[0]["review_status"] == "pending_review"
    assert professional_passage(source | {"supported_excerpts": []}, original)[1] == []


@pytest.mark.skipif(not os.getenv("QIHU_P27_RAG_TEST"), reason="requires isolated P2 index")
def test_six_corpora_preserve_source_and_audit_publication_status(world):  # noqa: F811
    _, _, _, _, elder, path = world
    for _, question, prefix, expected in QUERIES:
        result = request(elder, "POST", new_turn(elder, path), json={"text": question}).json()
        assert result["evidence"] and all(item["id"].startswith(prefix) for item in result["evidence"])
        sources = {item["id"]: item for item in result["evidence"]}
        rows = result["professional_explanations"]
        assert {row["review_status"] for row in rows} == ({expected} if expected else set())
        for row in rows:
            source = sources[row["evidence_id"]]
            assert row["original_text"] in source["text"]
            assert row["source_url"] == source["source_url"] and row["locator"] == source["locator"]
            assert bool(row["text"]) == (expected == "reviewed")
            assert row["subquestion_ids"] == [
                task["id"] for task in result["subquestions"] if row["evidence_id"] in task["evidence_ids"]
            ]
        if expected == "pending_review":
            assert PENDING_NOTICE in result["answer"]


@pytest.mark.skipif(not os.getenv("QIHU_P27_RAG_TEST"), reason="requires isolated P2 index")
def test_reviewed_sentences_bind_to_distinct_subquestions(world):  # noqa: F811
    _, _, _, _, elder, path = world
    question = "长辈听话费劲，怎样说短句？用餐时电视干扰注意力，如何布置？"
    result = request(elder, "POST", new_turn(elder, path), json={"text": question}).json()
    tasks = result["subquestions"]
    assert len(tasks) == 2
    for row in result["professional_explanations"]:
        assert row["review_status"] == "reviewed" and row["review_version"] == "p106-zh-v1"
        assert len(row["subquestion_ids"]) == 1
    assert {row["subquestion_ids"][0] for row in result["professional_explanations"]} == {task["id"] for task in tasks}
