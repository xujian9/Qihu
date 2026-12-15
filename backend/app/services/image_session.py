"""Ephemeral, per-elder isolated in-memory store for multi-turn image dialogue.

Images stored here are EXIF-stripped JPEGs kept strictly in memory with a short TTL
(default 30 minutes). They are never written to disk, never added to the family photo
album, and never persisted to long-term personal memory.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
from uuid import uuid4

SESSION_TTL_SECONDS = 30 * 60
MAX_SESSION_IMAGES = 64
MAX_HISTORY_TURNS = 6


@dataclass
class SessionImage:
    image_id: str
    elder_id: str
    actor_id: str
    conversation_id: str | None
    image_bytes: bytes
    metadata: dict
    created_at: float
    expires_at: float
    turns: list[dict[str, str]] = field(default_factory=list)
    visual_cache: dict[str, dict] = field(default_factory=dict)


class ImageSessionStore:
    def __init__(self, *, ttl_seconds: float = SESSION_TTL_SECONDS, max_items: int = MAX_SESSION_IMAGES):
        self._ttl = ttl_seconds
        self._max_items = max_items
        self._lock = Lock()
        self._items: OrderedDict[str, SessionImage] = OrderedDict()

    def _purge_expired(self, now_ts: float) -> None:
        expired = [key for key, item in self._items.items() if item.expires_at <= now_ts]
        for key in expired:
            self._items.pop(key, None)

    def store(
        self,
        *,
        elder_id: str,
        actor_id: str,
        image_bytes: bytes,
        metadata: dict,
        conversation_id: str | None = None,
    ) -> SessionImage:
        now_ts = monotonic()
        image_id = uuid4().hex
        entry = SessionImage(
            image_id=image_id,
            elder_id=elder_id,
            actor_id=actor_id,
            conversation_id=conversation_id,
            image_bytes=image_bytes,
            metadata=dict(metadata),
            created_at=now_ts,
            expires_at=now_ts + self._ttl,
        )
        with self._lock:
            self._purge_expired(now_ts)
            while len(self._items) >= self._max_items:
                self._items.popitem(last=False)
            self._items[image_id] = entry
        return entry

    def get(self, image_id: str, *, elder_id: str, actor_id: str | None = None) -> SessionImage | None:
        now_ts = monotonic()
        with self._lock:
            self._purge_expired(now_ts)
            entry = self._items.get(image_id)
            if entry is None:
                return None
            if entry.elder_id != elder_id:
                return None
            if actor_id is not None and entry.actor_id != actor_id:
                return None
            entry.expires_at = now_ts + self._ttl
            self._items.move_to_end(image_id)
            return entry

    def append_turn(self, image_id: str, *, elder_id: str, user_question: str, assistant_answer: str) -> None:
        with self._lock:
            entry = self._items.get(image_id)
            if entry is None or entry.elder_id != elder_id:
                return
            entry.turns.append({"user": user_question, "assistant": assistant_answer})
            if len(entry.turns) > MAX_HISTORY_TURNS:
                entry.turns = entry.turns[-MAX_HISTORY_TURNS:]

    def delete(self, image_id: str, *, elder_id: str) -> bool:
        with self._lock:
            entry = self._items.get(image_id)
            if entry is None or entry.elder_id != elder_id:
                return False
            self._items.pop(image_id, None)
            return True

    def clear_conversation(self, *, elder_id: str, conversation_id: str) -> int:
        with self._lock:
            keys = [
                key
                for key, item in self._items.items()
                if item.elder_id == elder_id and item.conversation_id == conversation_id
            ]
            for key in keys:
                self._items.pop(key, None)
            return len(keys)


def get_image_session_store(app) -> ImageSessionStore:
    store = getattr(app.state, "image_sessions", None)
    if store is None:
        store = ImageSessionStore()
        app.state.image_sessions = store
    return store
