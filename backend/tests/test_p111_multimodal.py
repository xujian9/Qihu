import json
import os
from datetime import datetime
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image
from pydantic import ValidationError
from test_p1 import make_elder, request
from test_p31_memory import confirm, new_turn, propose
from test_p31_memory import world as world

from app.services.care_planning import local_now
from app.services.companion_media import VisionObservation
from app.services.multimodal_context import PerceptionEvent


def perception(response):
    context = response.json()["context"]
    assert context["perception_version"] == 1
    assert context["request_id"] == response.headers["X-Request-Id"]
    events = context["perception_events"]
    for event in events:
        PerceptionEvent.model_validate(event)
        assert datetime.fromisoformat(event["occurred_at"]) <= datetime.fromisoformat(event["valid_until"])
        assert event["authorization"] == "current_turn" and event["confidence"] is None
        assert not ({"actor_id", "elder_id", "session_id", "text"} & event.keys())
    return events


def test_perception_is_bound_to_authorized_conversation_and_has_unique_events(world):
    _, _, _, owner, elder, path = world
    endpoint = new_turn(elder, path)
    payload = {"text": "一起聊聊天气吧。"}
    first = request(elder, "POST", endpoint, json=payload)
    first_event, = perception(first)
    first_context = first.json()["context"]
    task, = first_context["tasks"]
    assert task["status"] == "fallback" and task["request_event_ids"] == [first_event["event_id"]]
    assert first_context["reply"] == {"id": first.headers["X-Request-Id"], "status": "model_unavailable",
                                      "delivery": "fallback", "task_ids": [task["id"]]}
    second_event, = perception(request(elder, "POST", endpoint, json=payload))
    assert first_event["status"] == "received" and first_event["provenance"] == "user_expression"
    assert first_event["event_id"] != second_event["event_id"]
    assert first.json()["context"]["conversation_id"] == endpoint.split("/")[-2]
    request(owner, "POST", endpoint, 404, json=payload)
    other = new_turn(owner, f"/elders/{make_elder(owner)}")
    request(elder, "POST", other, 404, json=payload)
    with pytest.raises(ValidationError):
        PerceptionEvent.model_validate(first_event | {"confidence": 1.5})


def test_perception_reports_unconfirmed_speech_safety_and_redaction(world):
    _, model, _, _, elder, path = world
    endpoint = new_turn(elder, path)
    speech = {"original": "你好", "language": "zh-CN", "confirmed": False, "source": "server"}
    pending = request(elder, "POST", endpoint, json={"text": "你好", "speech": speech})
    event, = perception(pending)
    assert (event["status"], event["risk"], event["provenance"]) == (
        "pending_confirmation", "clarification", "asr_text",
    )
    assert not pending.json()["evidence"]
    task, = pending.json()["context"]["tasks"]
    assert task["request_event_ids"] == [event["event_id"]] and not task["evidence_ids"]
    urgent = request(elder, "POST", endpoint, json={
        "text": "你好", "speech": speech | {"original": "我突然胸痛，呼吸困难。"},
    })
    assert perception(urgent)[0]["risk"] == "rule_escalated"
    assert urgent.json()["context"]["safety"] == "blocked" and not model.calls
    private = request(elder, "POST", endpoint, json={
        "text": "我的身份证号是秘密。", "speech": speech | {"original": "我的身份证号是秘密。"},
    })
    assert private.json()["context"]["asr"] is None
    assert perception(private)[0]["status"] == "withheld"
    assert perception(private)[0]["evidence_ref"] is None
    assert not private.json()["context"]["tasks"][0]["request_event_ids"]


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
    task, = [task for task in confirmed["context"]["tasks"] if task["intent"] == "professional"]
    assert task["request_event_ids"] == [confirmed["context"]["perception_events"][0]["event_id"]]
    assert task["evidence_ids"] and set(task["evidence_ids"]) <= {entry["id"] for entry in confirmed["evidence"]}
    request(elder, "POST", endpoint, 403, json={"text": text, "speech": speech, "propose_memory": True})


@pytest.mark.skipif(not os.getenv("QIHU_P27_RAG_TEST"), reason="needs published P2 assets")
def test_corrected_cantonese_text_routes_to_professional_evidence_without_changing_asr(world):
    _, _, _, _, elder, path = world
    endpoint = new_turn(elder, path)
    original = "迎接上外劳人反复提问点算"
    speech = {"original": original, "language": "zh-HK", "confirmed": True, "source": "server"}
    reply = request(elder, "POST", endpoint, json={
        "text": "認知障礙老人反覆提問點算？", "dialect_original": original, "speech": speech,
    }).json()
    assert reply["context"]["asr"]["original"] == original
    assert reply["context"]["asr"]["source"] == "server"
    assert not reply["candidate"]
    task, = [task for task in reply["context"]["tasks"] if task["intent"] == "professional"]
    assert task["evidence_ids"] and reply["context"]["professional"][0]["source_url"]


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
    tasks = {task["intent"]: task for task in reply["context"]["tasks"]}
    assert tasks["memory"]["evidence_ids"] == [fact["id"]] and not tasks["plan"]["plan_item_ids"]
    assert request(elder, "GET", path + "/care-planning/today").json()["suggestions"][0]["id"] == plan["id"]
    request(elder, "POST", path + f'/care-planning/plans/{plan["id"]}/transition',
            json={"action": "confirm", "revision": plan["revision"]})
    request(elder, "POST", path + f'/memory-facts/{fact["id"]}/revoke')
    reply = request(elder, "POST", endpoint, json=question).json()
    assert not reply["context"]["memory"] and "京剧" not in reply["answer"]
    assert reply["context"]["plan"]["items"][0]["id"] == plan["id"]
    assert {item["intent"] for item in reply["subquestions"]} == {"memory", "plan"}
    tasks = {task["intent"]: task for task in reply["context"]["tasks"]}
    assert not tasks["memory"]["evidence_ids"] and tasks["plan"]["plan_item_ids"] == [plan["id"]]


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
    observed = request(elder, "POST", uri, json={"text": "什么颜色？"})
    response = observed.json()
    text_event, vision_event = perception(observed)
    assert text_event["modality"] == "text"
    assert vision_event["status"] == vision_event["provenance"] == "test_provider"
    assert vision_event["source"] == "family_photo"
    assert response["context"]["delivery"] == "test_provider"
    assert response["context"]["vision"]["observation"] == "看起来是红色。"
    assert response["context"]["vision"]["provenance"] == "test_provider"
    assert response["context"]["memory"] == [{"id": fact["id"], "revision": 1, "status": "authorized_at_delivery"}]
    tasks = {task["intent"]: task for task in response["context"]["tasks"]}
    assert tasks["companion"]["status"] == "test_output" and not tasks["companion"]["observation_event_ids"]
    assert tasks["memory"]["evidence_ids"] == [fact["id"]] and not tasks["memory"]["observation_event_ids"]
    request(owner, "POST", uri, 403, json={"text": "什么颜色？"})
    request(elder, "POST", path + f'/memory-facts/{fact["id"]}/revoke')
    app.state.p7_vision_provider = None
    degraded = request(elder, "POST", uri, json={"text": "什么颜色？"})
    response = degraded.json()
    assert perception(degraded)[1]["status"] == "unavailable"
    assert perception(degraded)[1]["provenance"] == "no_inference"
    assert response["context"]["vision"]["provenance"] == "no_inference"
    assert not response["context"]["memory"] and "教书" not in response["answer"]
    assert all(not task["evidence_ids"] and not task["observation_event_ids"] for task in response["context"]["tasks"])
