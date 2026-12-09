from contextlib import closing

from test_p1 import enrolled, factory, invite, make_elder, request  # noqa: F401,F811


def test_private_conversation_even_for_same_elder_family(factory):  # noqa: F811
    with (
        closing(enrolled(factory)) as owner,
        closing(enrolled(factory, "elder")) as elder,
        closing(enrolled(factory)) as outsider,
    ):
        elder_id = make_elder(owner)
        self_relation = invite(owner, elder, elder_id, "self")
        path = f"/elders/{elder_id}/conversations"
        conversation = request(elder, "POST", path, 201).json()["id"]
        messages = f"{path}/{conversation}/messages"
        saved = request(elder, "POST", messages, 201, json={"text": "仅本人可见的虚构对话。"}).json()
        assert request(owner, "GET", path).json()["total"] == 0
        assert request(elder, "GET", messages).json()["items"][0]["id"] == saved["id"]
        request(owner, "GET", messages, 404)
        request(owner, "POST", messages, 404, json={"text": "不应写入"})
        request(owner, "DELETE", f"{path}/{conversation}", 404)
        request(outsider, "GET", messages, 404)
        request(elder, "GET", messages.replace(elder_id, make_elder(outsider)), 404)
        request(
            owner, "POST", f"/elders/{elder_id}/memory-candidates", 404,
            json={"title": "试图关联私密来源", "category": "家庭故事", "content": "虚构", "source_message_id": saved["id"]},
        )
        request(elder, "POST", messages, 422, json={"text": "虚构", "user_id": saved["id"]})
        family = f"/elders/{elder_id}/family"
        challenger = request(owner, "POST", family, 201, json={"name": "另一个登录人", "relation": "家属"}).json()
        request(owner, "POST", f"{family}/{challenger['id']}/invite", 409, json={"permission": "self"})
        request(owner, "DELETE", f"{family}/{self_relation}", 403)
