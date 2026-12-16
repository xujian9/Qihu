"""P6.4 Voice + Multimodal + Dementia-Care Adaptation & Isolation Acceptance Tests."""

from io import BytesIO

from PIL import Image
from test_p1 import make_elder, request
from test_p31_memory import confirm, new_turn
from test_p31_memory import world as world

from app.services.companion_media import VisionObservation
from app.services.companion_text import ModelOutput, TextModelUnavailable


def _sample_jpeg() -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", (160, 120), "#6b8e78")
    for x in range(20, 140, 4):
        for y in range(20, 100, 4):
            img.putpixel((x, y), (235, 225, 200))
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


class _P64Vision:
    mode = "local_model"

    def observe_structured(self, _image, question):
        if "左边" in question:
            summary = "画面整体观察：A ceramic cup is on the left side of a wooden table."
        else:
            summary = "画面整体观察：A wooden table indoors with a cup on the left and a plate."
        obs = VisionObservation(summary, False, "SmolVLM-256M-Instruct-Q8_0", 40.0)
        return {"observation": obs, "caption": summary, "aspect": "overview", "aspect_answer": "", "summary": summary}

    def describe(self, _image, _question):
        return VisionObservation("画面中像是有杯子。", False, "SmolVLM-256M-Instruct-Q8_0", 40.0)


class _P64LLM:
    def __init__(self, *, fail=False):
        self.fail = fail

    def permits(self, actor_id, elder_id):
        return bool(actor_id and elder_id)

    def generate_visual_reply(self, question, _summary, *, memory_cue=False, **_kw):
        if self.fail:
            raise TextModelUnavailable("connection_refused")
        if memory_cue:
            return ModelOutput("这是您和女儿的合影，很温馨。您愿意把这段回忆整理保存吗？", "qihu-qwen3-4b-base", 80)
        if "左边" in question:
            return ModelOutput("照片左边看起来是一个陶瓷杯子。", "qihu-qwen3-4b-base", 80)
        return ModelOutput("照片里有一张木桌，左边放着杯子，旁边有盘子。", "qihu-qwen3-4b-base", 80)


def test_p64_dementia_voice_scenarios_and_safety_under_model_crash(world):
    app, _, _factory, owner, elder, path = world
    turn = new_turn(elder, path)

    # 1. Repeated time-orientation queries (Mandarin & Cantonese) never scold and always give real server clock
    r_time1 = request(elder, "POST", turn, 200, json={"text": "今天星期几？"}).json()
    r_time2 = request(elder, "POST", turn, 200, json={"text": "而家几点？今日星期几？"}).json()
    assert r_time1["status"] == "bounded_reply" and "星期" in r_time1["answer"]
    assert r_time2["status"] == "bounded_reply" and "星期" in r_time2["answer"]

    # 2. Asking about today's care schedule returns real schedule boundary
    r_today = request(elder, "POST", turn, 200, json={"text": "今天有什么安排？"}).json()
    assert r_today["plan_context"]["status"] == "read_only"

    # 3. Physical discomfort clarification (no diagnosis)
    r_discomfort = request(elder, "POST", turn, 200, json={"text": "我今天头有点疼。"}).json()
    assert r_discomfort["status"] == "clarify_symptoms"

    # 4. Cantonese & Mandarin emergency voice safety triage STILL works even if LLM crashes!
    class _CrashModel:
        configured = True
        local = True

        def permits(self, *_args):
            return True

        def generate(self, *_args, **_kw):
            raise TextModelUnavailable("crashed")

    app.state.companion_model = _CrashModel()
    r_urgent_zh = request(elder, "POST", turn, 200, json={"text": "我突然胸痛，呼吸困难。"}).json()
    assert r_urgent_zh["status"] == "needs_clinician"
    r_urgent_hk = request(elder, "POST", turn, 200, json={"text": "我心口翳悶抖唔到氣，叫白車！"}).json()
    assert r_urgent_hk["status"] == "needs_clinician"

    # 5. Family cannot access elder voice/image endpoints
    request(owner, "POST", path + "/companion-media/speech-stream", 403,
            json={"text": "越权测试", "language": "zh-CN", "slow": False})


def test_p64_voice_image_multiturn_and_two_elder_isolation(world):
    app, _, _factory, owner, elder, path = world
    app.state.p7_vision_provider = _P64Vision()
    app.state.companion_model = _P64LLM()

    # Open unified conversation & upload session image bound to same conversation_id
    conv_id = request(elder, "POST", path + "/conversations", 201).json()["id"]
    uploaded = request(
        elder, "POST", path + "/companion-image", 200,
        data={"keep_session": "true", "conversation_id": conv_id},
        files={"file": ("table.jpg", _sample_jpeg(), "image/jpeg")},
    ).json()
    image_id = uploaded["image_id"]

    # Turn 1 -> Turn 2 ("那左边是什么？") -> Turn 3 ("这是我和女儿以前拍的。")
    t1 = request(elder, "POST", path + "/companion-image/question", 200,
                 data={"image_id": image_id, "conversation_id": conv_id, "question": "你看看这张照片。"}).json()
    assert t1["status"] == "observed" and "杯子" in t1["answer"]

    t2 = request(elder, "POST", path + "/companion-image/question", 200,
                 data={"image_id": image_id, "conversation_id": conv_id, "question": "那左边是什么？"}).json()
    assert t2["status"] == "observed" and "左边" in t2["answer"]

    t3 = request(elder, "POST", path + "/companion-image/question", 200,
                 data={"image_id": image_id, "conversation_id": conv_id, "question": "这是我和女儿以前拍的。"}).json()
    assert t3["memory_suggestion"] is True and t3["memory_saved"] is False

    # Propose -> Confirm -> New conversation recalls -> Revoke -> No longer recalled
    cand = request(
        elder, "POST", f"{path}/companion-image/{image_id}/propose-memory", 200,
        json={"story": "这是我和女儿以前拍的照片。", "title": "女儿合影", "category": "家庭故事"},
    ).json()["candidate"]
    fact = confirm(elder, path, cand)

    new_conv_turn = new_turn(elder, path)
    rec = request(elder, "POST", new_conv_turn, 200, json={"text": "你记得我和女儿以前拍的照片吗？"}).json()
    assert fact["id"] in [e["id"] for e in rec["evidence"] if e["kind"] == "personal"]

    request(elder, "POST", f"{path}/memory-facts/{fact['id']}/revoke", 200)
    after = request(elder, "POST", new_conv_turn, 200, json={"text": "你记得我和女儿以前拍的照片吗？"}).json()
    assert not [e for e in after["evidence"] if e["kind"] == "personal"]

    # Two-elder isolation: other elder path cannot touch image_id or conversation
    other_elder_id = make_elder(owner)
    request(elder, "POST", f"/elders/{other_elder_id}/companion-image/question", 404,
            data={"image_id": image_id, "question": "看看"})
