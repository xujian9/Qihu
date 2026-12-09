"""Authorization-independent contracts for explicitly configured media providers."""

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class VoiceSample:
    wav: bytes


@dataclass(frozen=True)
class VideoCue:
    start_ms: int
    end_ms: int


class AuthorizedVoiceProvider(Protocol):
    def accepts(self, speaker_id: str, voice_id: str) -> bool: ...

    def preview(self, voice_id: str, text: str) -> VoiceSample: ...


class CancellableVoiceProvider(Protocol):
    def accepts(self, speaker_id: str, voice_id: str) -> bool: ...

    async def preview_async(self, voice_id: str, text: str) -> VoiceSample: ...


class CompanionVideoProvider(Protocol):
    def ready(self) -> bool: ...

    def deliver(self, session_id: str, approved_reply: str) -> VideoCue | None: ...

    def stop(self, session_id: str) -> None: ...


class LiveVideoProvider(CompanionVideoProvider, Protocol):
    """Owns a bounded session and an idempotent stop, even if the browser never connects."""

    mode: str
    def open(self, session_id: str) -> None: ...

    def playback(self, session_id: str) -> AsyncIterator[bytes]: ...

    def interrupt(self, session_id: str) -> None: ...


class RTCVideoProvider(CompanionVideoProvider, Protocol):
    mode: str

    def open(self, session_id: str) -> None: ...

    async def answer_offer(self, session_id: str, sdp: str) -> str: ...

    def interrupt(self, session_id: str) -> None: ...


class StreamingSpeechProvider(Protocol):
    def ready(self) -> bool: ...

    async def synthesize(self, text: str, language: str, slow: bool) -> bytes: ...


class RecognitionStream(Protocol):
    async def feed(self, pcm: bytes) -> str: ...

    async def finish(self) -> str: ...


class StreamingASRProvider(Protocol):
    def open(self, language: str) -> AbstractAsyncContextManager[RecognitionStream]: ...


class VisionProvider(Protocol):
    def describe(self, image: bytes, question: str) -> "VisionObservation": ...


@dataclass(frozen=True)
class VisionObservation:
    description: str
    uncertain: bool
    model: str | None = None
    elapsed_ms: float | None = None
    reason: str | None = None
