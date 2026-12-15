"""Short-lived routing context, scoped to the verified session and conversation."""

import re
from base64 import urlsafe_b64encode
from contextlib import contextmanager
from hashlib import sha256
from hmac import digest
from json import dumps, loads
from secrets import token_hex

from cryptography.fernet import Fernet, InvalidToken
from redis.exceptions import RedisError, WatchError

from app.core.errors import Problem
from app.dependencies.security import redis_call
from app.services.companion_preferences import MOOD_TTL, Cue

CONTEXT_SECONDS = 600
DIALOGUE_TURNS = 32
OPENING_REFERENCE = re.compile(r"最(?:开始|早|初)|开头|第一(?:轮|条|句)|一开始")
TOPIC_CHANGE = ("换个话题", "换个说法", "不说这个")


def dialogue_window(turns, question, story_action):
    """Select bounded raw dialogue, using the opening turn only on explicit reference."""
    if story_action == "start" or question.startswith(TOPIC_CHANGE):
        return ()
    candidates = [turn for turn in turns if turn["assistant"] and (
        turn["story"] == "delivered" if story_action == "continue" else not turn["story"]
    )]
    tail = 2 if story_action else 3
    opening = candidates[0] if not story_action and len(candidates) > tail and OPENING_REFERENCE.search(question) else None
    recent = []
    remaining = 2750
    if opening:
        remaining -= len((opening["user"] + opening["assistant"]).encode()) + 96
    for turn in reversed(candidates[-tail:]):
        cost = len((turn["user"] + turn["assistant"]).encode()) + 96
        if cost > remaining:
            break
        recent.append(turn)
        remaining -= cost
    return (*((opening,) if opening else ()), *reversed(recent))


class TurnContext:
    def __init__(self, request, user_id, elder_id, conversation_id):
        scope = f"{request.state.sid}:{user_id}:{elder_id}:{conversation_id}"
        secret = request.app.state.settings.jwt_secret.get_secret_value().encode()
        key = digest(secret, f"qihu/turn-context/v1/{scope}".encode(), "sha256")
        self.box = Fernet(urlsafe_b64encode(key))
        self.digest_key = key
        self.key = "qihu:turn:v1:" + sha256(scope.encode()).hexdigest()
        self.active_key = "qihu:turn:active:" + sha256(f"{user_id}:{elder_id}:{conversation_id}".encode()).hexdigest()
        self.redis = request.app.state.cache

    @contextmanager
    def single_turn(self):
        token = token_hex(16)
        if not redis_call(self.redis.set, self.active_key, token, nx=True, ex=90):
            raise Problem(409, "turn_in_progress", "这一轮仍在处理。请稍后再发送。")
        try:
            yield
        finally:
            try:
                with self.redis.pipeline() as pipeline:
                    pipeline.watch(self.active_key)
                    if pipeline.get(self.active_key) == token:
                        pipeline.multi()
                        pipeline.delete(self.active_key)
                        pipeline.execute()
            except (RedisError, WatchError):
                # A transient disconnect leaves only the expiring lease.
                pass

    def read(self, *, channel=""):
        key = f"{self.key}:{channel}" if channel else self.key
        try:
            value = self.redis.get(key)
            return self.box.decrypt(value.encode(), ttl=CONTEXT_SECONDS).decode() if value else ""
        except (RedisError, InvalidToken):
            return ""

    def save(self, anchor, *, channel=""):
        key = f"{self.key}:{channel}" if channel else self.key
        try:
            if anchor:
                self.redis.set(key, self.box.encrypt(anchor.encode()).decode(), ex=CONTEXT_SECONDS)
            else:
                self.redis.delete(key)
        except RedisError:
            # Routing continuity is optional. Session and permission checks still fail closed.
            pass

    def dialogue(self):
        try:
            turns = loads(self.read(channel="dialogue") or "[]")
        except ValueError:
            return []
        if not isinstance(turns, list):
            return []
        return [turn for turn in turns[-DIALOGUE_TURNS:] if isinstance(turn, dict) and
                all(isinstance(turn.get(key), str) for key in ("user", "assistant", "story"))]

    def save_dialogue(self, turns):
        self.save(dumps(turns[-DIALOGUE_TURNS:], ensure_ascii=False) if turns else "", channel="dialogue")

    def story(self):
        try:
            value = self.redis.get(f"{self.key}:fiction")
            if value:
                entry = loads(self.box.decrypt(value.encode(), ttl=CONTEXT_SECONDS))
                return entry["passages"], entry["character"]
        except (RedisError, InvalidToken, ValueError, KeyError, TypeError):
            pass
        return [], ""

    def save_story(self, passages, character=""):
        key = f"{self.key}:fiction"
        try:
            if passages:
                entry = {"passages": passages[-2:], "character": character}
                self.redis.set(key, self.box.encrypt(dumps(entry, ensure_ascii=False).encode()).decode(),
                               ex=CONTEXT_SECONDS)
            else:
                self.redis.delete(key)
        except RedisError:
            pass

    def mood_key(self, generation):
        return f"{self.key}:cue:{generation}"

    def reply_digest(self, value=None):
        key = f"{self.key}:reply-digest"
        try:
            if value is not None:
                self.redis.set(key, digest(self.digest_key, value.encode(), "sha256").hex(), ex=CONTEXT_SECONDS)
                return ""
            return self.redis.get(key) or ""
        except RedisError:
            return ""

    def repeated_reply(self, normalized: str) -> bool:
        return self.reply_digest() == digest(self.digest_key, normalized.encode(), "sha256").hex()

    def get_cue(self, generation):
        try:
            value = self.redis.get(self.mood_key(generation))
            cue = Cue.decode(self.box.decrypt(value.encode(), ttl=MOOD_TTL)) if value else None
            return cue if cue and cue.weight() else None
        except (RedisError, InvalidToken):
            return None

    def set_cue(self, generation, cue):
        redis_call(self.redis.set, self.mood_key(generation), self.box.encrypt(cue.encode().encode()).decode(),
                   ex=MOOD_TTL)

    def clear_cue(self, generation):
        redis_call(self.redis.delete, self.mood_key(generation))
