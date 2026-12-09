import json
import os
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image
from test_p1 import request
from test_p31_memory import confirm, new_turn, propose
from test_p31_memory import world as world

from app.services.care_planning import local_now
from app.services.companion_media import VisionObservation


@pytest.mark.skipif(not os.getenv("QIHU_P27_RAG_TEST"), reason="needs published P2 assets")
def test_confirmed_speech_preserves_provenance_and_uses_professional_evidence(world):
    _, _, _, _, elder, path = world
    endpoint = new_turn(elder, path)
    text = "长辈听话费劲，怎样说短句？"
    speech = {"original": text, "language": "zh-CN", "confirmed": False, "source": "server"}
    pending = request(elder, "POST", endpoint, json={"text": text, "speech": speech}).json()
    assert pending["status"] == "clarify_transcript" and not pending["evidence"]
    assert len(pending["context"]["trace"]) == 1
    urgent = request(elder, "POST", endpoint, json={"text": "我突然胸痛，呼吸困难。", "speech": speech}).json()
    assert urgent["context"]["safety"] == "blocked"
    confirmed = request(elder, "POST", endpoint, json={"text": text, "speech": speech | {"confirmed": True}}).json()
    assert confirmed["context"]["modality"] == "speech"
    assert confirmed["context"]["asr"]["original"] == text
    assert confirmed["context"]["professional"][0]["source_url"]
    request(elder, "POST", endpoint, 403, json={"text": text, "speech": speech, "propose_memory": True})


def test_plan_lookup_composes_with_authorized_preference_and_never_writes(world):
    _, _, _, owner, elder, path = world
    endpoint = new_turn(elder, path)
    fact = confirm(elder, path, propose(elder, endpoint, "我喜欢听京剧。"))
    plan = request(owner, "POST", path + "/care-planning/plans", 201, json={
        "kind": "activity", "start_day": local_now().date().isoformat(), "at": "10:00", "repeat": "once",
        "reminder": False, "source": "suggestion", "title": None, "request_key": str(uuid4()),
    }).json()
    question = {"text": "你记得我喜欢听什么吗？今天有什么活动安排？"}
    reply = request(elder, "POST", endpoint, json=question).json()
    assert not reply["context"]["plan"]["items"] and reply["context"]["memory"][0]["id"] == fact["id"]
    assert request(elder, "GET", path + "/care-planning/today").json()["suggestions"][0]["id"] == plan["id"]
    request(elder, "POST", path + f'/care-planning/plans/{plan["id"]}/transition',
            json={"action": "confirm", "revision": plan["revision"]})
    request(elder, "POST", path + f'/memory-facts/{fact["id"]}/revoke')
    reply = request(elder, "POST", endpoint, json=question).json()
    assert not reply["context"]["memory"] and "京剧" not in reply["answer"]
    assert reply["context"]["plan"]["items"][0]["id"] == plan["id"]
    assert {item["intent"] for item in reply["subquestions"]} == {"memory", "plan"}


def test_photo_observation_has_separate_versioned_memory_and_rechecks_revocation(world):
    app, _, _, owner, elder, path = world
    fact = confirm(elder, path, propose(elder, new_turn(elder, path), "我以前在学校教书。"))
    relation = next(row["id"] for row in request(elder, "GET", path + "/family").json()["items"]
                    if row["linked"] and row["permission"] == "owner")
    request(elder, "POST", path + f'/memory-facts/{fact["id"]}/shares', 204, json={"relation_id": relation})
    raw = BytesIO()
    Image.new("RGB", (64, 64), "red").save(raw, "PNG")
    photo = request(owner, "POST", path + "/photos", 201, data={"metadata": json.dumps({
        "title": "虚构照片", "confirmed": True, "memoryIds": [fact["id"]], "people": [],
    })}, files={"image": ("synthetic.png", raw.getvalue(), "image/png")}).json()
    uri = path + f'/companion-media/photos/{photo["id"]}/observe'
    request(owner, "PUT", path + "/photos/homepage", json={"id": photo["id"]})

    class Vision:
        def describe(self, _content, _question):
            return VisionObservation("看起来是红色。", uncertain=False)

    app.state.p7_vision_provider = Vision()
    response = request(elder, "POST", uri, json={"text": "什么颜色？"}).json()
    assert response["context"]["delivery"] == "test_provider"
    assert response["context"]["vision"]["observation"] == "看起来是红色。"
    assert response["context"]["memory"] == [{"id": fact["id"], "revision": 1, "status": "authorized_at_delivery"}]
    request(owner, "POST", uri, 403, json={"text": "什么颜色？"})
    request(elder, "POST", path + f'/memory-facts/{fact["id"]}/revoke')
    response = request(elder, "POST", uri, json={"text": "什么颜色？"}).json()
    assert not response["context"]["memory"] and "教书" not in response["answer"]
