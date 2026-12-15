"""Short-lived, one-use ASR evidence for the authenticated photo question."""

import hashlib
import json
import re
from time import time
from uuid import uuid4

from app.core.errors import Problem
from app.dependencies.security import redis_call

RECEIPT_TTL = 120
COLORS = "红|紅|蓝|藍|绿|綠|黄|黃|橙|紫|白|黑|灰|粉"
OBJECTS = "杯子|杯|碗|盘子|盤子|苹果|蘋果|书|書|衬衫|襯衫"
TRADITIONAL = str.maketrans("紅藍綠黃盤蘋書襯", "红蓝绿黄盘苹书衬")
PREFIX = rf"(?:我看到的|画面里的|畫面裏的|照片里的|照片裏的|这(?:个|只|本)|這(?:個|隻|本))?(?P<object>{OBJECTS})"
SPOKEN_COLOR = re.compile(rf"{PREFIX}(?:是|係)(?P<color>{COLORS})色(?:的|嘅)?[。！!]?$")
VISION_COLOR = re.compile(rf"{PREFIX}(?:看起来是|看起來是|呈|是)(?P<color>{COLORS})色(?:的)?[。！!]?$")


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _key(scope, token):
    return "qihu:photo-speech:" + _digest(json.dumps([*scope, token], separators=(",", ":")))


def issue(cache, scope, text, language):
    text = text.strip()[:300]
    if not text:
        return {}
    token = uuid4().hex
    payload = {"digest": _digest(text), "language": language, "expires_at": time() + RECEIPT_TTL}
    redis_call(cache.set, _key(scope, token), json.dumps(payload), ex=RECEIPT_TTL)
    return {"photo_receipt": token}


def consume(cache, scope, receipt):
    raw = redis_call(cache.getdel, _key(scope, receipt.token))
    if raw:
        record = json.loads(raw)
        if (record["language"] == receipt.language and record["digest"] == _digest(receipt.original)
                and record["expires_at"] > time()):
            return record["expires_at"]
    raise Problem(409, "photo_speech_invalid", "这段转写已失效或不属于当前对话。请重新说一次，或改用打字。")


def compare_colors(spoken, observation):
    """Compare only explicit, single-object color statements about the same object."""
    speech, vision = SPOKEN_COLOR.fullmatch(spoken.strip()), VISION_COLOR.fullmatch(observation.strip())
    if not speech or not vision:
        return "not_comparable"
    if object_name(speech) != object_name(vision):
        return "not_comparable"
    return "consistent" if speech["color"].translate(TRADITIONAL) == vision["color"].translate(TRADITIONAL) else "conflict"


def object_name(match):
    name = match["object"].translate(TRADITIONAL)
    return "杯子" if name == "杯" else name


def stated_object(text):
    if match := SPOKEN_COLOR.fullmatch(text.strip()):
        return object_name(match)
    return None
