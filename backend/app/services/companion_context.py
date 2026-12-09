"""Short-lived routing context, scoped to the verified session and conversation."""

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

    def read(self):
        try:
            value = self.redis.get(self.key)
            return self.box.decrypt(value.encode(), ttl=CONTEXT_SECONDS).decode() if value else ""
        except (RedisError, InvalidToken):
            return ""

    def save(self, anchor):
        try:
            if anchor:
                self.redis.set(self.key, self.box.encrypt(anchor.encode()).decode(), ex=CONTEXT_SECONDS)
            else:
                self.redis.delete(self.key)
        except RedisError:
            # Routing continuity is optional. Session and permission checks still fail closed.
            pass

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
