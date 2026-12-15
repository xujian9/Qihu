"""P6.2.0 acceptance tests: session image upload, SmolVLM -> Qwen3-4B multi-turn,
error surfacing, memory boundary, and multi-elder / family isolation.
"""

from io import BytesIO

from PIL import Image
from test_p1 import make_elder, request
from test_p31_memory import world as world

from app.services.companion_media import VisionObservation
from app.services.companion_text import ModelOutput, TextModelUnavailable


def _sample_jpeg(color="#b24030", size=(160, 120)) -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", size, color)
    for x in range(20, 140, 4):
        for y in range(20, 100, 4):
            img.putpixel((x, y), (240, 220, 190))
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


class _StubVision:
    mode = "local_model"

    def __init__(self, *, fail=False):
        self.fail = fail
        self.calls = []

    def describe(self, _image, _question):
        return VisionObservation("画面中像是有杯子。", False, "SmolVLM-256M-Instruct-Q8_0", 42.0)

    def observe_structured(self, _image, question):
        self.calls.append(question)
        if self.fail:
            raise OSError("SmolVLM worker unreachable")
        obs = VisionObservation(
            "画面整体观察：A red ceramic cup on a wooden table indoors.",
            False,
            "SmolVLM-256M-Instruct-Q8_0",
            55.0,
        )
        return {
            "observation": obs,
            "caption": "A red ceramic cup on a wooden table indoors.",
            "aspect": "color" if "颜色" in question else "overview",
            "aspect_answer": "The cup is red and white." if "颜色" in question else "",
            "summary": obs.description,
        }


class _StubLLM:
    def __init__(self, *, fail_reason: str | None = None):
        self.fail_reason = fail_reason
        self.calls = []

    def permits(self, actor_id, elder_id):
        return bool(actor_id and elder_id)

    def generate_visual_reply(self, question, visual_summary, *, history=(), memory_cue=False, uncertain=False, **_kw):
        self.calls.append({
            "question": question,
            "visual_summary": visual_summary,
            "history_len": len(history),
            "memory_cue": memory_cue,
            "uncertain": uncertain,
        })
        if self.fail_reason:
            raise TextModelUnavailable(self.fail_reason)
        if memory_cue:
            text = "这张和女儿一起拍的照片一定很珍贵。如果您愿意，可以告诉我是否想把这段回忆分享或保存下来。"
        elif "颜色" in question:
            text = "从照片上看，这个杯子主要是红色的，桌面上偏暖木色。"
        elif "东西" in question:
            text = "画面里最明显的是放在木桌上的一个陶瓷杯子。"
        else:
            text = "照片里可以看到一张室内的木桌上放着一个红色的陶瓷杯子，画面很温馨。"
        return ModelOutput(answer=text, model="qihu-qwen3-4b-base", latency_ms=120)


def test_p620_multiturn_pipeline_and_memory_boundary(world):
    app, _, _factory, _owner, elder, path = world
    vision = _StubVision()
    llm = _StubLLM()
    app.state.p7_vision_provider = vision
    app.state.companion_model = llm

    # 1. Invalid format & >4MB rejected cleanly
    request(elder, "POST", path + "/companion-image", 422,
            data={"keep_session": "true"},
            files={"file": ("bad.txt", b"not an image", "text/plain")})
    request(elder, "POST", path + "/companion-image", 413,
            data={"keep_session": "true"},
            files={"file": ("huge.jpg", b"\xff\xd8" + b"0" * (4 * 1024 * 1024 + 10), "image/jpeg")})

    # 2. Upload with keep_session=true returns image_id + metadata
    uploaded = request(
        elder, "POST", path + "/companion-image", 200,
        data={"keep_session": "true"},
        files={"file": ("cup.jpg", _sample_jpeg(), "image/jpeg")},
    ).json()
    image_id = uploaded["image_id"]
    assert image_id
    assert uploaded["format"] == "JPEG"
    assert uploaded["filename"] == "cup.jpg"
    assert uploaded["size_bytes"] > 0

    # 3. Four-turn multi-turn conversation using ONLY image_id (no re-upload!)
    t1 = request(elder, "POST", path + "/companion-image/question", 200,
                 data={"image_id": image_id, "question": "你看看这张照片。"}).json()
    assert t1["status"] == "observed"
    assert t1["vision_model"] == "SmolVLM-256M-Instruct-Q8_0"
    assert t1["llm_model"] == "qihu-qwen3-4b-base"
    assert t1["image_id"] == image_id
    assert t1["request_id"]
    assert "杯子" in t1["answer"]

    t2 = request(elder, "POST", path + "/companion-image/question", 200,
                 data={"image_id": image_id, "question": "这是什么颜色？"}).json()
    assert t2["status"] == "observed"
    assert "红" in t2["answer"]
    assert llm.calls[-1]["history_len"] == 1

    t3 = request(elder, "POST", path + "/companion-image/question", 200,
                 data={"image_id": image_id, "question": "你觉得这是什么东西？"}).json()
    assert t3["status"] == "observed"
    assert llm.calls[-1]["history_len"] == 2

    t4 = request(elder, "POST", path + "/companion-image/question", 200,
                 data={"image_id": image_id, "question": "这是我以前和女儿一起拍的。"}).json()
    assert t4["status"] == "observed"
    assert t4["memory_suggestion"] is True
    assert t4["memory_saved"] is False
    assert llm.calls[-1]["memory_cue"] is True
    assert llm.calls[-1]["history_len"] == 3

    # Verify nothing was auto-saved to long-term memory!
    facts_res = request(elder, "GET", path + "/memory-facts", 200).json()
    cands_res = request(elder, "GET", path + "/memory-candidates", 200).json()
    assert facts_res["items"] == []
    assert cands_res["items"] == []

    # 4. Delete session image cleanly invalidates follow-up
    deleted = request(elder, "DELETE", f"{path}/companion-image/{image_id}", 200).json()
    assert deleted["deleted"] is True
    request(elder, "POST", path + "/companion-image/question", 404,
            data={"image_id": image_id, "question": "再看看"})


def test_p620_error_surfacing_and_isolation(world):
    app, _, _factory, owner, elder, path = world
    app.state.p7_vision_provider = _StubVision()
    app.state.companion_model = _StubLLM()

    uploaded = request(
        elder, "POST", path + "/companion-image", 200,
        data={"keep_session": "true"},
        files={"file": ("tea.jpg", _sample_jpeg(), "image/jpeg")},
    ).json()
    image_id = uploaded["image_id"]

    # Family role cannot upload session image or query elder's session image
    request(owner, "POST", path + "/companion-image", 403,
            data={"keep_session": "true"},
            files={"file": ("tea.jpg", _sample_jpeg(), "image/jpeg")})
    request(owner, "POST", path + "/companion-image/question", 403,
            data={"image_id": image_id, "question": "这是什么？"})

    # Cross-elder isolation: another elder path cannot access elder's image_id
    other_elder_id = make_elder(owner)
    request(elder, "POST", f"/elders/{other_elder_id}/companion-image/question", 404,
            data={"image_id": image_id, "question": "这是什么？"})

    # SmolVLM error is explicitly surfaced (never faked!)
    app.state.p7_vision_provider = _StubVision(fail=True)
    v_err = request(elder, "POST", path + "/companion-image/question", 200,
                    data={"image_id": image_id, "question": "你看看这张照片。"}).json()
    assert v_err["status"] == "unavailable"
    assert v_err["error_reason"] == "vision_oserror"
    assert "SmolVLM" in v_err["answer"]

    # Qwen3-4B error is explicitly surfaced (never hidden as normal companionship!)
    app.state.p7_vision_provider = _StubVision(fail=False)
    app.state.companion_model = _StubLLM(fail_reason="timeout")
    l_err = request(elder, "POST", path + "/companion-image/question", 200,
                    data={"image_id": image_id, "question": "你看看这张照片。"}).json()
    assert l_err["status"] == "llm_error"
    assert l_err["error_reason"] == "llm_timeout"
    assert "Qwen3-4B" in l_err["answer"]
