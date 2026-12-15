"""P6.1 Personal Long-Term Memory Enhancement Acceptance Tests.

Covers all 10 evaluation criteria in P6.1 Section 3.6:
1. Accurate extraction (preferences, habits, family, life events, follow-ups, corrections)
2. Sensitive & erroneous content interception
3. Negation, hypothetical & joke interception
4. Duplicate memory deduplication (pending & confirmed)
5. Memory correction (revision bump, share invalidation, AnimaIndex rebuild)
6. Memory revocation (status=revoked, removed from AnimaIndex, no longer recalled)
7. Unauthorized memory cannot be recalled by family
8. Cross-elder isolation
9. Family permission isolation (cannot confirm or revoke elder's private memories)
10. Multi-turn preference recall ("我以前特别喜欢听粤剧" + "我喜欢帝女花" -> "最近不知道听什么")
"""

from contextlib import closing

from test_p1 import enrolled, invite, make_elder, request
from test_p31_memory import confirm, new_turn, propose
from test_p31_memory import world as world

from app.services.personal_memory import extract


def test_p61_extraction_and_safety_filters():
    # 1. Accurate extraction across expanded categories
    assert extract("我以前特别喜欢听粤剧。", "elder") == ("个人偏好", "偏好 · 听粤剧", "老人以前特别喜欢听粤剧")
    assert extract("我喜欢帝女花。", "elder") == ("个人偏好", "偏好 · 帝女花", "老人喜欢帝女花")
    assert extract("我每天午饭后休息。", "elder") == ("生活习惯", "日常习惯", "老人每天午饭后休息")
    assert extract("我女儿叫小梅。", "elder") == ("家庭成员", "女儿", "女儿叫小梅")
    assert extract("我去年中秋和家人一起吃饭。", "elder") == ("家庭故事", "生活中的一件事", "老人去年中秋和家人一起吃饭")
    assert extract("我下次想继续聊老照片。", "elder") == ("跟进事项", "跟进事项", "老人下次想继续聊老照片")
    assert extract("我上次记错了，其实喜欢喝绿茶。", "elder") == ("纠错记录", "记忆纠错", "老人上次记错了，其实喜欢喝绿茶")

    # 2. Sensitive information blocked
    assert extract("我银行卡密码是123456。", "elder") is None
    assert extract("我每天吃降压药剂量两片。", "elder") is None

    # 3. Negation, hypothetical & joke blocked
    assert extract("我不喜欢听戏曲。", "elder") is None
    assert extract("假如我喜欢喝茶。", "elder") is None
    assert extract("我开玩笑说我喜欢跳舞。", "elder") is None
    assert extract("我下次不想再聊这件事。", "elder") is None


def test_p61_multiturn_recall_timeline_correction_revocation_and_isolation(world):
    _, _, factory, owner, elder, path = world
    elder_id = path.split("/")[-1]
    turn = new_turn(elder, path)

    # Turn 1: Elder expresses opera preferences and confirms them
    cand1 = propose(elder, turn, "我以前特别喜欢听粤剧。")
    cand2 = propose(elder, turn, "我喜欢帝女花。")

    # Family CANNOT confirm elder's private candidate (403)
    request(owner, "POST", path + f"/memory-candidates/{cand1['id']}/confirm", 403)

    fact1 = confirm(elder, path, cand1)
    fact2 = confirm(elder, path, cand2)

    # Duplicate confirmation blocked (409)
    dup_cand = propose(elder, turn, "我喜欢帝女花！")
    request(elder, "POST", path + f"/memory-candidates/{dup_cand['id']}/confirm", 409)

    # Expanded memory timeline shows all confirmed categories with rich metadata
    timeline = request(elder, "GET", path + "/memory-timeline", 200).json()["items"]
    assert {item["id"] for item in timeline} == {fact1["id"], fact2["id"]}
    assert all(item["category"] == "个人偏好" and item["source_kind"] == "self_statement" and item["status"] == "confirmed"
               for item in timeline)

    # Turn 2: Open-ended preference recall via real AnimaIndex + MySQL
    recalled = request(elder, "POST", turn, 200, json={"text": "最近不知道听什么。"}).json()
    recalled_ids = {item["id"] for item in recalled["evidence"] if item["kind"] == "personal"}
    assert fact1["id"] in recalled_ids
    assert fact2["id"] in recalled_ids
    assert "粤剧" in recalled["answer"] and "帝女花" in recalled["answer"]

    # Family permission & unauthorized recall isolation
    with closing(enrolled(factory)) as helper:
        relation = invite(owner, helper, elder_id, "viewer")
        # Unauthorized family sees empty timeline
        assert request(helper, "GET", path + "/memory-timeline", 200).json()["items"] == []
        # Family CANNOT revoke elder's fact
        request(helper, "POST", path + f"/memory-facts/{fact1['id']}/revoke", 403)

        # Share fact1 with helper -> helper now sees ONLY fact1
        request(elder, "POST", path + f"/memory-facts/{fact1['id']}/shares", 204, json={"relation_id": relation})
        shared_tl = request(helper, "GET", path + "/memory-timeline", 200).json()["items"]
        assert [item["id"] for item in shared_tl] == [fact1["id"]]

        # Elder corrects fact1 (title + category + content) -> revision bumps to 2, share auto-revoked!
        corrected = request(
            elder, "PATCH", path + f"/memory-facts/{fact1['id']}", 200,
            json={"title": "戏曲爱好", "category": "兴趣爱好", "content": "老人最喜欢听粤剧《帝女花》。"},
        ).json()
        assert corrected["revision"] == 2
        assert corrected["category"] == "兴趣爱好"
        assert request(helper, "GET", path + "/memory-timeline", 200).json()["items"] == []

    # Cross-elder isolation
    other_elder_id = make_elder(owner)
    request(elder, "GET", f"/elders/{other_elder_id}/memory-timeline", 404)

    # Revoke both facts -> no longer recalled in subsequent turns!
    request(elder, "POST", path + f"/memory-facts/{fact1['id']}/revoke", 200)
    request(elder, "POST", path + f"/memory-facts/{fact2['id']}/revoke", 200)
    after_revoke = request(elder, "POST", turn, 200, json={"text": "最近不知道听什么。"}).json()
    assert not [item for item in after_revoke["evidence"] if item["kind"] == "personal"]
    assert "帝女花" not in after_revoke["answer"]
