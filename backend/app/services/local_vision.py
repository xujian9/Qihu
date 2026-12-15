"""Single-slot CPU vision inference, restricted to a fixed loopback runtime."""

import re
from base64 import b64encode
from io import BytesIO
from threading import BoundedSemaphore
from time import perf_counter

import httpx
from PIL import Image, ImageChops, ImageFilter, ImageStat

from app.services.companion_media import VisionObservation

OBJECTS = {
    "cup": "杯子", "bottle": "瓶子", "bowl": "碗", "plate": "盘子", "spoon": "勺子",
    "chair": "椅子", "table": "桌子", "sofa": "沙发", "book": "书", "flower": "花",
    "plant": "植物", "lamp": "灯", "phone": "手机", "clock": "钟表", "apple": "苹果",
    "banana": "香蕉", "umbrella": "雨伞", "dog": "狗", "cat": "猫", "people": "人物",
}
COLORS = {"red": "红色", "orange": "橙色", "yellow": "黄色", "green": "绿色", "blue": "蓝色",
          "purple": "紫色", "black": "黑色", "white": "白色", "brown": "棕色", "gray": "灰色"}
SCENES = {"indoors": "室内", "outdoors": "室外"}
MODEL = "SmolVLM-256M-Instruct-Q8_0"
ALIAS = "qihu-smolvlm"
ORIGIN = "http://127.0.0.1:8073"


class LocalVision:
    mode = "local_model"

    def __init__(self, origin: str = ORIGIN):
        cleaned = (origin or ORIGIN).rstrip("/")
        if not cleaned.startswith(("http://127.0.0.1:", "http://localhost:")):
            raise ValueError("LocalVision origin must use loopback http://127.0.0.1 or http://localhost.")
        self.slot = BoundedSemaphore(1)
        self.origin = cleaned
        self.alias = ALIAS
        self.model = MODEL

    def ready(self) -> bool:
        try:
            with httpx.Client(trust_env=False, timeout=0.4) as client:
                reply = client.get(self.origin + "/v1/models")
                reply.raise_for_status()
                return any(model.get("id") == self.alias for model in reply.json()["data"])
        except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
            return False

    def describe(self, image: bytes, question: str) -> VisionObservation:
        return self.analyze(image, question)

    def describe_object_color(self, image: bytes, subject: str) -> VisionObservation:
        start = perf_counter()
        tag = next((name for name, label in OBJECTS.items() if label == subject), None)
        if tag is None:
            return self.observation(start, reason="model_uncertain")
        observed = self.analyze(image, "")
        if observed.uncertain:
            return observed
        if observed.description != f"画面中像是有{subject}。":
            return self.observation(start, reason="model_uncertain")
        color = self.analyze(image, "", color_subject=tag)
        if color.uncertain:
            return color
        return self.observation(start, color.description.replace("主要物品", subject, 1))

    def analyze(self, image: bytes, question: str, *, baseline=False, color_subject: str | None = None) -> VisionObservation:
        start = perf_counter()
        if issue := quality_issue(image):
            return self.observation(start, reason=issue)
        if not self.slot.acquire(blocking=False):
            raise TimeoutError("Vision worker busy")
        try:
            choices, prompt = question_choices(question) if color_subject is None else (
                COLORS, f"What is the color of the main {color_subject} visible in the photo? "
                        "If it is absent or its color is unclear, answer unknown.",
            )
            multiple = choices is OBJECTS and any(term in question.casefold() for term in (
                "哪些", "多种", "两种", "两个", "几件", "objects", "both"
            ))
            if multiple:
                prompt = ("Which everyday objects can you clearly see?" if baseline else
                          "What are the two main everyday objects in the picture?")
            first = read_labels(self.predict(image, choices, prompt, multiple=multiple, baseline=baseline),
                                choices, multiple, baseline=baseline)
            if not first:
                return self.observation(start, reason="model_uncertain")
            # The second pass names visible objects without seeing the first answer or an ordered list.
            alternate = dict(reversed(tuple(choices.items()))) if baseline else choices
            second = read_labels(self.predict(image, alternate, prompt, multiple=multiple, verify=True,
                                              baseline=baseline),
                                 choices, multiple, baseline=baseline)
            agreed = tuple(label for label in first if label in second) if multiple and not baseline else first
            if not agreed or (not multiple or baseline) and second != first:
                return self.observation(start, reason="model_disagreement")
            label = "、".join(agreed)
            if choices is COLORS:
                description = f"主要物品看起来是{label}。"
            elif choices is SCENES:
                description = f"画面看起来像是在{label}拍摄的。"
            elif multiple and len(agreed) == 1:
                description = f"目前能辨认出的只有{label}，其他物品看不清。"
            else:
                description = f"画面中像是有{label}。"
            return self.observation(start, description)
        finally:
            self.slot.release()

    def observation(self, start, description="", *, reason=None):
        return VisionObservation(description, not description, self.model, round((perf_counter() - start) * 1000, 2),
                                 reason=reason)

    def predict(self, image: bytes, choices: dict[str, str], prompt: str, *,
                multiple=False, verify=False, baseline=False) -> str:
        data_uri = "data:image/jpeg;base64," + b64encode(image).decode("ascii")
        requested = "one or two labels separated by a comma" if multiple else "exactly one label"
        options = ", ".join(choices)
        if baseline:
            instructions = ("Use only clear visible evidence in this image. " if verify else "")
            instructions += f"Return {requested}. Use unknown when no label is clearly visible. Labels: {options}, unknown."
        elif verify:
            instructions = ("Name the two visible everyday objects, separated by a comma." if multiple else
                            "Answer briefly with only the name of the object or one label.")
            instructions += " If unclear, say unknown."
        elif multiple:
            instructions = f"Name up to two visible objects from {options}, separated by a comma, or answer unknown."
        else:
            instructions = f"Answer one word only. Choose from: {options}, unknown."
        payload = {
            "model": self.alias, "temperature": 0, "max_tokens": 16, "cache_prompt": False,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": data_uri}},
                {"type": "text", "text": f"{prompt} {instructions}"},
            ]}],
        }
        try:
            with httpx.Client(trust_env=False, timeout=httpx.Timeout(12, connect=0.6)) as client:
                response = client.post(self.origin + "/v1/chat/completions", json=payload)
                response.raise_for_status()
                body = response.json()
            if body["model"] != self.alias or body["usage"]["completion_tokens"] <= 0:
                raise ValueError("Unexpected model response")
            answer = body["choices"][0]["message"]["content"]
            if isinstance(answer, str):
                return answer
        except (httpx.HTTPError, ValueError, TypeError, IndexError, KeyError) as exc:
            raise OSError("Local vision worker response unavailable") from exc
        raise OSError("Invalid local vision output")

    def predict_freeform(self, image: bytes, prompt: str, *, max_tokens: int = 72) -> str:
        data_uri = "data:image/jpeg;base64," + b64encode(image).decode("ascii")
        payload = {
            "model": self.alias,
            "temperature": 0,
            "max_tokens": max_tokens,
            "cache_prompt": False,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": data_uri}},
                {"type": "text", "text": prompt},
            ]}],
        }
        try:
            with httpx.Client(trust_env=False, timeout=httpx.Timeout(18, connect=0.8)) as client:
                response = client.post(self.origin + "/v1/chat/completions", json=payload)
                response.raise_for_status()
                body = response.json()
            if body["model"] != self.alias or body["usage"]["completion_tokens"] <= 0:
                raise ValueError("Unexpected model response")
            answer = body["choices"][0]["message"]["content"]
            if isinstance(answer, str):
                return " ".join(answer.strip().split())
        except (httpx.HTTPError, ValueError, TypeError, IndexError, KeyError) as exc:
            raise OSError(f"Local vision worker response unavailable: {exc}") from exc
        raise OSError("Invalid local vision output")

    def observe_structured(self, image: bytes, question: str) -> dict:
        """Run real SmolVLM visual observation returning structured facts for Qwen3-4B."""
        start = perf_counter()
        if issue := quality_issue(image):
            obs = self.observation(start, reason=issue)
            return {
                "observation": obs,
                "caption": "",
                "aspect": "quality",
                "aspect_answer": "",
                "summary": "",
            }
        if not self.slot.acquire(blocking=False):
            raise TimeoutError("Vision worker busy")
        try:
            q_lower = question.casefold()
            caption = self.predict_freeform(
                image,
                "Briefly describe what is clearly visible in this photograph in 1 to 2 short factual sentences, "
                "mentioning the main objects, their colors, and the setting. Do not guess names or private identities.",
                max_tokens=72,
            )
            aspect = "overview"
            aspect_answer = ""
            if any(term in q_lower for term in ("颜色", "什么色", "色彩", "color", "colour")):
                aspect = "color"
                aspect_answer = self.predict_freeform(
                    image,
                    "What are the main colors clearly visible on the main subject and background of this photograph? "
                    "Answer in one short factual sentence.",
                    max_tokens=40,
                )
            elif any(term in q_lower for term in ("什么东西", "是什么", "物品", "东西", "拿的", "手里", "what is")):
                aspect = "object"
                aspect_answer = self.predict_freeform(
                    image,
                    "What is the main everyday object or subject clearly visible in this photograph? "
                    "Answer in one short factual sentence without guessing private identities.",
                    max_tokens=40,
                )
            elif any(term in q_lower for term in ("室内", "室外", "户外", "哪里", "地方", "环境", "indoors", "outdoors")):
                aspect = "scene"
                aspect_answer = self.predict_freeform(
                    image,
                    "Describe whether this photograph looks indoors or outdoors and what setting is visible. "
                    "Answer in one short factual sentence.",
                    max_tokens=40,
                )

            summary_parts = []
            if caption:
                summary_parts.append(f"画面整体观察：{caption}")
            if aspect_answer and aspect_answer.casefold() != caption.casefold():
                label_map = {"color": "颜色观察", "object": "主要物品观察", "scene": "场景环境观察"}
                summary_parts.append(f"{label_map.get(aspect, '专项观察')}：{aspect_answer}")
            summary = "\n".join(summary_parts).strip()
            obs = self.observation(start, summary, reason=None if summary else "model_uncertain")
            return {
                "observation": obs,
                "caption": caption,
                "aspect": aspect,
                "aspect_answer": aspect_answer,
                "summary": summary,
            }
        finally:
            self.slot.release()


def quality_issue(data: bytes) -> str | None:
    with Image.open(BytesIO(data), formats=("JPEG",)) as image:
        if min(image.size) < 64:
            return "too_small"
        sample = image.copy()
    sample.thumbnail((128, 128), Image.Resampling.LANCZOS)
    gray = sample.convert("L")
    # Remove fine-grained noise before checking whether the frame has spatial structure.
    smooth = gray.filter(ImageFilter.BoxBlur(4))
    histogram = smooth.histogram()
    if sum(histogram[:24]) >= smooth.width * smooth.height * .98:
        return "too_dark"
    if max(ImageStat.Stat(sample.filter(ImageFilter.BoxBlur(4))).stddev) < 4:
        return "no_structure"
    # Use RGB so a colored subject on a similar-luminance background can still pass.
    fine_detail = ImageChops.difference(sample, sample.filter(ImageFilter.BoxBlur(2)))
    if max(ImageStat.Stat(fine_detail).mean) < .65:
        return "insufficient_detail"
    return None


def question_choices(question: str):
    question = question.casefold()
    if any(term in question for term in ("颜色", "什么色", "color", "colour")):
        return COLORS, "What is the color of the main object in the photograph?"
    if any(term in question for term in ("室内", "室外", "户外", "在哪里拍", "indoors", "outdoors")):
        return SCENES, "Is this photograph taken indoors or outdoors?"
    return OBJECTS, "What is the most obvious everyday object or subject in the photograph?"


def read_labels(answer: str, choices: dict[str, str], multiple: bool, *, baseline=False) -> tuple[str, ...]:
    value = answer.strip().casefold().rstrip(".!").strip()
    tokens = re.split(r"\s*(?:,|\band\b)\s*", value) if multiple else [value]
    tokens = [re.sub(r"^(?:a|an|the) ", "", token) for token in tokens]
    if multiple and not baseline:
        tokens = [re.sub(r"^(?:" + "|".join(COLORS) + r") ", "", token) for token in tokens]
    aliases = {"person": "people", "persons": "people", "grey": "gray"}
    if not baseline:
        aliases.update({"mug": "cup", "cups": "cup", "mugs": "cup", "bottles": "bottle", "books": "book",
                        "clocks": "clock", "plates": "plate", "chairs": "chair", "spoons": "spoon"})
    tokens = [aliases.get(token, token) for token in tokens]
    if not 1 <= len(tokens) <= 2 or any(token not in choices for token in tokens):
        return ()
    return tuple(sorted({choices[token] for token in tokens}))
