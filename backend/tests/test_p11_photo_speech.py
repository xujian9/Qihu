import json
from contextlib import asynccontextmanager
from io import BytesIO

import pytest
from PIL import Image
from starlette.websockets import WebSocketDisconnect
from test_p1 import request
from test_p31_memory import new_turn
from test_p31_memory import world as world

from app.api import experience
from app.services import photo_speech
from app.services.companion_media import VisionObservation
from app.services.local_vision import LocalVision


class AsrFixture:
    def __init__(self, transcript):
        self.transcript = transcript

    @asynccontextmanager
    async def open(self, _language):
        yield self

    async def finish(self):
        return self.transcript


class VisionFixture:
    mode = "local_model"
    calls = 0

    def describe(self, _image, _question):
        self.calls += 1
        return VisionObservation("杯子看起来是红色。", uncertain=False, model="test-fixture")


def conversation(client, path):
    return new_turn(client, path).split("/")[-2]


def transcribe(app, client, path, conversation_id, original="这只杯子是蓝色的。"):
    app.state.stream_asr = AsrFixture(original)
    uri = path + "/companion-media/asr-stream"
    if conversation_id:
        uri += "?photo_conversation_id=" + conversation_id
    with client.websocket_connect("/api/v1" + uri, headers={"Origin": app.state.settings.cors_origins[0]}) as stream:
        assert stream.receive_json() == {"type": "ready"}
        stream.send_text("end")
        return stream.receive_json()


def ask(client, path, conversation_id, final, *, status=200, confirmed=True, text=None):
    image = BytesIO()
    Image.new("RGB", (32, 32), "red").save(image, "PNG")
    form = {"question": text or final["text"], "conversation_id": conversation_id,
            "speech": json.dumps({"token": final["photo_receipt"], "original": final["text"],
                                  "language": "zh-CN", "confirmed": confirmed})}
    return request(client, "POST", path + "/companion-image/question", status, data=form,
                   files={"file": ("fictional.png", image.getvalue(), "image/png")}).json()


def test_conflict_and_agreement_use_the_same_object_without_creating_facts(world):
    app, model, _, _, elder, path = world
    app.state.p7_vision_provider = VisionFixture()
    session = conversation(elder, path)
    assert "photo_receipt" not in transcribe(app, elder, path, None)
    final = transcribe(app, elder, path, session)
    response = ask(elder, path, session, final)
    context = response["context"]
    assert context["modality"] == "image_speech" and response["status"] == "needs_confirmation"
    assert context["fusion"] == {"status": "conflict",
                                 "event_ids": [item["event_id"] for item in context["perception_events"]]}
    assert context["asr"]["original"] == final["text"]
    assert context["vision"]["observation"] is None
    assert not context["memory"] and not model.calls
    task, = context["tasks"]
    assert context["reply"]["delivery"] == "clarification"
    assert context["reply"]["task_ids"] == [task["id"]]
    assert task["comparison_event_ids"] == context["fusion"]["event_ids"] and not task["observation_event_ids"]
    next_final = transcribe(app, elder, path, session, "这只杯子是红色的。")
    consistent = ask(elder, path, session, next_final)["context"]
    assert consistent["fusion"]["status"] == "consistent"
    assert consistent["tasks"][0]["observation_event_ids"] == [consistent["perception_events"][1]["event_id"]]
    assert consistent["tasks"][0]["comparison_event_ids"] == consistent["fusion"]["event_ids"]
    history = request(elder, "GET", path + f"/conversations/{session}/traces").json()["items"]
    assert {row["modality"] for row in history} == {"image_speech"} and len(history) == 2
    assert history[1]["tasks"][0]["event_ids"] == context["fusion"]["event_ids"]
    assert "这个杯子" not in str(history)
    assert not request(elder, "GET", path + "/memory-facts").json()["items"]


def test_receipt_requires_confirmation_scope_integrity_and_single_use(world):
    app, _, _, owner, elder, path = world
    session, other = conversation(elder, path), conversation(elder, path)
    with pytest.raises(WebSocketDisconnect):
        transcribe(app, elder, path, conversation(owner, path))
    final = transcribe(app, elder, path, session)
    ask(elder, path, session, final, status=422, confirmed=False)
    ask(elder, path, other, final, status=409)
    ask(owner, path, session, final, status=403)
    response = ask(elder, path, session, final)
    assert response["status"] == "unavailable"
    assert response["context"]["fusion"]["status"] == "not_comparable"
    task, = response["context"]["tasks"]
    assert task["status"] == "fallback" and not task["comparison_event_ids"] and not task["observation_event_ids"]
    ask(elder, path, session, final, status=409)
    another = transcribe(app, elder, path, session)
    ask(elder, path, session, another | {"text": "杯子是黑色。"}, status=409)


def test_expiry_and_original_high_risk_precede_image_inference(world, monkeypatch):
    app, _, _, _, elder, path = world
    provider = VisionFixture()
    app.state.p7_vision_provider = provider
    session = conversation(elder, path)
    monkeypatch.setattr(photo_speech, "time", lambda: 100)
    final = transcribe(app, elder, path, session)
    monkeypatch.setattr(photo_speech, "time", lambda: 100 + photo_speech.RECEIPT_TTL)
    ask(elder, path, session, final, status=409)
    urgent = transcribe(app, elder, path, session, "我突然胸痛，呼吸困难。")
    result = ask(elder, path, session, urgent, text="杯子是蓝色的。")
    assert result["status"] == "needs_clinician"
    assert result["context"]["fusion"]["status"] == "not_processed" and provider.calls == 0
    final = transcribe(app, elder, path, session)
    monkeypatch.setattr(experience, "time", lambda: 1000)
    result = ask(elder, path, session, final, status=409)
    assert result["error"]["code"] == "photo_speech_expired" and provider.calls == 1


def test_album_speech_withdrawal_is_rechecked_after_vision(world):
    app, _, _, owner, elder, path = world
    session = conversation(elder, path)
    image = BytesIO()
    Image.new("RGB", (32, 32), "red").save(image, "PNG")
    photo = request(owner, "POST", path + "/photos", 201,
                    data={"metadata": json.dumps({"title": "测试照片", "confirmed": True, "people": []})},
                    files={"image": ("fictional.png", image.getvalue(), "image/png")}).json()
    request(owner, "PUT", path + "/photos/homepage", json={"id": photo["id"]})

    class RevokedVision(VisionFixture):
        def describe(self, content, question):
            request(owner, "DELETE", path + f'/photos/{photo["id"]}', 204)
            return super().describe(content, question)

    app.state.p7_vision_provider = RevokedVision()
    final = transcribe(app, elder, path, session)
    response = request(elder, "POST", path + f'/companion-media/photos/{photo["id"]}/observe', 404,
                       params={"conversation_id": session}, json={
                           "text": final["text"], "speech": {
                               "token": final["photo_receipt"], "original": final["text"],
                               "language": "zh-CN", "confirmed": True,
                           },
                       }).json()
    assert "context" not in response and app.state.p7_vision_provider.calls == 1


@pytest.mark.parametrize(("text", "observation"), [
    ("杯子是红色吗？", "杯子是蓝色。"),
    ("杯子是红色。", "碗是蓝色。"),
    ("杯子是红色。", "杯子是蓝色和白色。"),
    ("杯子不是红色。", "杯子是蓝色。"),
])
def test_color_comparison_abstains_from_ambiguous_pairs(text, observation):
    assert photo_speech.compare_colors(text, observation) == "not_comparable"


def test_local_vision_anchors_the_color_prompt_to_an_observed_subject(monkeypatch):
    from app.services import local_vision

    monkeypatch.setattr(local_vision, "quality_issue", lambda _image: None)
    provider = LocalVision()
    prompts = []

    def predict(_image, choices, prompt, **_options):
        prompts.append(prompt)
        return "cup" if choices is local_vision.OBJECTS else "red"

    monkeypatch.setattr(provider, "predict", predict)
    unrelated = provider.describe_object_color(b"test-image", "碗")
    assert unrelated.uncertain and len(prompts) == 2
    result = provider.describe_object_color(b"test-image", "杯子")
    assert result.description == "杯子看起来是红色。"
    assert len(prompts) == 6 and all("main cup" in prompt for prompt in prompts[-2:])
    assert photo_speech.compare_colors("这只杯子是蓝色的。", result.description) == "conflict"
