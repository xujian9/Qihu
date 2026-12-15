"""P6.2 Multimodal Image + Personal Memory Fusion Acceptance Tests (Scenarios A-F)."""

from io import BytesIO

from PIL import Image
from test_p1 import make_elder, request
from test_p31_memory import confirm, new_turn
from test_p31_memory import world as world

from app.services.companion_media import VisionObservation
from app.services.companion_text import ModelOutput


def _sample_jpeg() -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", (160, 120), "#557799")
    for x in range(16, 144, 4):
        for y in range(16, 104, 4):
            img.putpixel((x, y), (220, 230, 210))
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


class _P62Vision:
    mode = "local_model"

    def observe_structured(self, _image, _question):
        obs = VisionObservation(
            "画面整体观察：Two people smiling outdoors in a park with green trees.",
            False,
            "SmolVLM-256M-Instruct-Q8_0",
            48.0,
        )
        return {"observation": obs, "caption": obs.description, "aspect": "overview", "aspect_answer": "", "summary": obs.description}

    def describe(self, _image, _question):
        return VisionObservation("画面看起来像是在室外拍摄的。", False, "SmolVLM-256M-Instruct-Q8_0", 48.0)


class _P62LLM:
    def permits(self, actor_id, elder_id):
        return bool(actor_id and elder_id)

    def generate_visual_reply(self, question, _summary, *, memory_cue=False, **_kw):
        if memory_cue:
            text = "原来是您和女儿一起拍的照片，真温馨。如果您愿意，可以把这段回忆整理成待确认记录，确认后我才会保存。"
        elif "公园" in question:
            text = "在公园里和女儿合影，听起来真是一段很美好的回忆。"
        else:
            text = "照片里看起来有几个人，背景像是在户外树荫下。您想和我聊聊这张照片吗？"
        return ModelOutput(answer=text, model="qihu-qwen3-4b-base", latency_ms=95)


def test_p62_scenarios_a_through_f(world):
    app, _, _factory, owner, elder, path = world
    app.state.p7_vision_provider = _P62Vision()
    app.state.companion_model = _P62LLM()

    # Scenario A: Upload photo & ask about photo content
    uploaded = request(
        elder, "POST", path + "/companion-image", 200,
        data={"keep_session": "true"},
        files={"file": ("park.jpg", _sample_jpeg(), "image/jpeg")},
    ).json()
    image_id = uploaded["image_id"]

    turn_a = request(elder, "POST", path + "/companion-image/question", 200,
                     data={"image_id": image_id, "question": "你看看这张照片。"}).json()
    assert turn_a["status"] == "observed"
    assert turn_a["vision_model"] == "SmolVLM-256M-Instruct-Q8_0"
    assert turn_a["llm_model"] == "qihu-qwen3-4b-base"

    # Scenario B: Elder adds photo story across follow-up turns
    turn_b1 = request(elder, "POST", path + "/companion-image/question", 200,
                      data={"image_id": image_id, "question": "这是我以前和女儿拍的。"}).json()
    assert turn_b1["memory_suggestion"] is True
    assert turn_b1["memory_saved"] is False

    turn_b2 = request(elder, "POST", path + "/companion-image/question", 200,
                      data={"image_id": image_id, "question": "在公园。"}).json()
    assert turn_b2["status"] == "observed"

    # Sensitive & negated photo story blocked (422)
    request(elder, "POST", f"{path}/companion-image/{image_id}/propose-memory", 422,
            json={"story": "我银行卡密码是888888。"})
    request(elder, "POST", f"{path}/companion-image/{image_id}/propose-memory", 422,
            json={"story": "我不是在公园拍的。"})

    # Scenario C: Elder proposes photo story candidate (pending) and explicitly confirms it
    proposed = request(
        elder, "POST", f"{path}/companion-image/{image_id}/propose-memory", 200,
        json={"story": "这是我以前和女儿在公园拍的照片。", "title": "公园合影回忆", "category": "家庭故事"},
    ).json()
    assert proposed["status"] == "candidate_pending"
    assert proposed["memory_saved"] is False
    cand = proposed["candidate"]
    assert cand["source_kind"] == "photo_story"

    # Family CANNOT propose or confirm elder's photo memory (403)
    request(owner, "POST", f"{path}/companion-image/{image_id}/propose-memory", 403,
            json={"story": "这是在公园拍的。"})
    request(owner, "POST", f"{path}/memory-candidates/{cand['id']}/confirm", 403)

    fact = confirm(elder, path, cand)

    # Scenario D: New text conversation recalls the confirmed photo story via AnimaIndex + MySQL
    new_conv_turn = new_turn(elder, path)
    recalled = request(elder, "POST", new_conv_turn, 200,
                       json={"text": "你记得我和女儿在公园拍的照片吗？"}).json()
    recalled_ids = [item["id"] for item in recalled["evidence"] if item["kind"] == "personal"]
    assert fact["id"] in recalled_ids
    assert "公园" in recalled["answer"]

    # Scenario E: Revoke memory -> subsequent query CANNOT recall revoked content
    request(elder, "POST", f"{path}/memory-facts/{fact['id']}/revoke", 200)
    after_revoke = request(elder, "POST", new_conv_turn, 200,
                           json={"text": "你记得我和女儿在公园拍的照片吗？"}).json()
    assert not [item for item in after_revoke["evidence"] if item["kind"] == "personal"]
    assert "公园" not in after_revoke["answer"]

    # Scenario F: Other elder cannot access this photo image_id (404)
    other_elder_id = make_elder(owner)
    request(elder, "POST", f"/elders/{other_elder_id}/companion-image/question", 404,
            data={"image_id": image_id, "question": "看看照片"})
    request(elder, "POST", f"/elders/{other_elder_id}/companion-image/{image_id}/propose-memory", 404,
            json={"story": "尝试越权记录"})
