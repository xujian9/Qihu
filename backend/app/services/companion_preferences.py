"""Personal response settings and short-lived, non-clinical conversation cues."""

import json
import re
from dataclasses import dataclass
from math import exp2
from time import time
from typing import Literal

from pydantic import Field

from app.schemas.contracts import Input

Mood = Literal["calm", "happy", "sad", "worried", "lonely"]
MOODS = ("calm", "happy", "sad", "worried", "lonely")
PREFERENCE_KEY = "companion_preferences"
MOOD_TTL = 900
CUES = re.compile(
    r"^(?:我(?:今天|刚才|这会儿|现在|有点儿?|有些|很|挺|特别|真|还是|感觉|觉得|心里|心情)*)"
    r"(?P<cue>开心|高兴|难过|伤心|担心|紧张|孤单|寂寞|平静)(?:了|呀|啊)?[。！!\s]*$"
)
UNCERTAIN = re.compile(r"好像|可能|也许|一点儿?说不清|如果|假如|开玩笑|不是|不觉得")
CUE_MOODS = {"开心": "happy", "高兴": "happy", "难过": "sad", "伤心": "sad",
             "担心": "worried", "紧张": "worried", "孤单": "lonely", "寂寞": "lonely", "平静": "calm"}


class CompanionPreferences(Input):
    form_of_address: Literal["respectful", "friendly"] = "respectful"
    tone: Literal["warm", "direct"] = "warm"
    pace: Literal["normal", "slow"] = "normal"
    length: Literal["brief", "standard"] = "standard"
    familiar_topic: Literal["none", "family", "music", "garden", "daily"] = "none"
    avoided_topic: Literal["none", "family", "music", "garden", "daily"] = "none"
    language: Literal["zh-CN", "zh-HK", "en-US"] = "zh-CN"
    family_contact: Literal["on_request", "when_missed"] = "when_missed"
    activity: Literal["none", "story", "music", "garden"] = "none"


class PreferenceRecord(Input):
    preferences: CompanionPreferences = Field(default_factory=CompanionPreferences)
    emotion_enabled: bool = False
    emotion_generation: int = 0
    family_editor_id: str | None = None


class EmotionUpdate(Input):
    enabled: bool


class EmotionCorrection(Input):
    mood: Mood


class PreferenceDelegate(Input):
    relation_id: str | None


def settings_for(elder):
    return PreferenceRecord.model_validate(elder.settings.get(PREFERENCE_KEY, {}))


@dataclass(frozen=True)
class Cue:
    mood: Mood
    source: Literal["expressed", "corrected"]
    at: float

    @classmethod
    def from_text(cls, text: str, *, timestamp: float | None = None):
        if UNCERTAIN.search(text) or not (match := CUES.fullmatch(text.strip())):
            return None
        return cls(CUE_MOODS[match["cue"]], "expressed", time() if timestamp is None else timestamp)

    @classmethod
    def decode(cls, value):
        try:
            mood, source, at = json.loads(value)
            if mood in MOODS and source in {"expressed", "corrected"} and isinstance(at, (int, float)):
                return cls(mood, source, at)
        except (TypeError, ValueError):
            pass
        return None

    def encode(self):
        return json.dumps((self.mood, self.source, self.at))

    def weight(self, *, timestamp=None):
        age = (time() if timestamp is None else timestamp) - self.at
        return exp2(-age / 240) if 0 <= age < MOOD_TTL else 0.0

    def public(self):
        return {"mood": self.mood, "source": self.source, "observed_at": self.at}


def style_reply(base, question, preferences: CompanionPreferences, cue: Cue | None, *, fresh=False, familiar_topic=None):
    signoff = "您" if preferences.form_of_address == "respectful" else "你"
    continuation = re.fullmatch(r"(?:嗯+|是的|好吧|想聊聊|您说|接着说|我想说说|陪我一会儿|我还想聊)[。！!\s]*", question)
    if cue and cue.weight() >= 0.25 and not fresh and continuation:
        if re.match(r"^(?:想聊聊|接着说|我想说说|我还想聊)", question):
            return f"好，{signoff}慢慢说。我听着。" if preferences.pace == "slow" else f"好，{signoff}慢慢说。想从哪儿说起都可以。"
        if re.match(r"^陪我一会儿", question):
            return f"好，我在这儿陪{signoff}一会儿。"
    if cue and cue.weight() >= 0.25 and (fresh or continuation):
        options = {
            "sad": f"听见{signoff}说心里难过。" if fresh else f"我可以陪{signoff}慢慢聊。",
            "lonely": f"听见{signoff}说有些孤单。" if fresh else f"我可以陪{signoff}说说话。",
            "worried": f"听见{signoff}说有些担心。" if fresh else "我们可以一件事一件事说。",
            "happy": f"很高兴听到{signoff}心情不错。" if fresh else "",
            "calm": "",
        }
        if options[cue.mood]:
            reply = options[cue.mood]
            return reply if preferences.length == "brief" else reply + "想先聊哪一件事？"
    if re.fullmatch(r"(?:你好|您好|陪我聊聊|和我聊聊天)[。！!\s]*", question):
        topic = preferences.familiar_topic if preferences.familiar_topic != "none" else familiar_topic or "none"
        if topic == "none":
            topic = {"story": "daily", "music": "music", "garden": "garden"}.get(preferences.activity, "none")
        if topic != preferences.avoided_topic:
            options = {"family": "聊聊家人", "music": "聊聊喜欢听的曲子", "garden": "聊聊花草", "daily": "聊聊今天的小事"}
            if topic in options:
                return f"{'我在。' if preferences.tone == 'warm' else ''}{signoff}想{options[topic]}吗？"
    if (preferences.family_contact == "on_request" or preferences.avoided_topic == "family") and "您想家人了" in base:
        base = "我在听。想和我聊聊您的感受吗？"
    if preferences.length == "brief" and "我在听。" in base:
        base = "我在听。您想聊什么？"
    return base if signoff == "您" else base.replace("您", "你")
