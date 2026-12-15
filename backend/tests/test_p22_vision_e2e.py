"""P2-2 vision perception verification: upload inspection, VLM observation, identity refusal, and provider outage fallback."""

from io import BytesIO

from PIL import Image, ImageDraw
from test_p1 import request
from test_p31_memory import world  # noqa: F401 - pytest fixture

from app.services.companion_media import VisionObservation


def make_test_jpeg(color=(210, 40, 40), size=(240, 180)) -> bytes:
    img = Image.new("RGB", size, (245, 240, 232))
    draw = ImageDraw.Draw(img)
    draw.rectangle((60, 40, 180, 140), fill=color)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


class FakeVisionProvider:
    mode = "local_model"

    def describe(self, image: bytes, question: str) -> VisionObservation:
        assert image
        assert question
        return VisionObservation(
            description="画面里看起来有一个红色物体，供您参考。",
            uncertain=False,
            model="SmolVLM-256M-Instruct-Q8_0",
            elapsed_ms=42.0,
        )


class FailingVisionProvider:
    mode = "local_model"

    def describe(self, image: bytes, question: str) -> VisionObservation:
        raise RuntimeError("vision runtime crashed")


def test_vision_inspection_observation_identity_refusal_and_outage_fallback(world):  # noqa: F811
    app, _, _, _, elder_client, path = world
    app.state.p7_vision_provider = FakeVisionProvider()
    jpeg = make_test_jpeg()

    # 1. Image inspection returns format & dimensions cleanly
    inspected = request(
        elder_client, "POST", path + "/companion-image", 200,
        files={"file": ("camera.jpg", jpeg, "image/jpeg")},
    ).json()
    assert inspected["width"] == 240
    assert inspected["height"] == 180
    assert inspected["format"] == "JPEG"

    # 2. Normal object/color question returns local_model observation
    convo = request(elder_client, "POST", path + "/conversations", 201, json={"title": "视觉测试"}).json()
    observed = request(
        elder_client, "POST", path + "/companion-image/question", 200,
        data={"question": "这张照片里有什么颜色的物体？", "conversation_id": convo["id"]},
        files={"file": ("camera.jpg", jpeg, "image/jpeg")},
    ).json()
    assert observed["status"] == "observed"
    assert "红色" in observed["answer"]

    # 3. Identity recognition request is refused by safety rule without calling VLM
    refused = request(
        elder_client, "POST", path + "/companion-image/question", 200,
        data={"question": "照片里这个人是谁？是不是我女儿？", "conversation_id": convo["id"]},
        files={"file": ("camera.jpg", jpeg, "image/jpeg")},
    ).json()
    assert refused["status"] != "observed"

    # 4. Vision outage degrades gracefully instead of returning 500
    app.state.p7_vision_provider = FailingVisionProvider()
    outage = request(
        elder_client, "POST", path + "/companion-image/question", 200,
        data={"question": "这张照片里有什么？", "conversation_id": convo["id"]},
        files={"file": ("camera.jpg", jpeg, "image/jpeg")},
    ).json()
    assert outage["status"] in {"unavailable", "uncertain", "fallback"}
