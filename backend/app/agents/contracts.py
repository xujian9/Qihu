"""P2–P8 provider boundaries. P1 exposes no model invocation endpoints."""

from dataclasses import dataclass
from threading import Event
from typing import TYPE_CHECKING, Callable, Literal, Protocol

if TYPE_CHECKING:
    from app.services.companion_text import ModelOutput


class IntentRouter(Protocol):
    """Optional adapter for a future classifier. Safety and permissions stay outside it."""

    def __call__(self, question: str, topic: str, previous: str = "") -> tuple[str, str, bool]: ...

@dataclass(frozen=True)
class AuthorizedContext:
    actor_id: str
    elder_id: str
    purpose: str


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str
    dialect: str | None
    confidence: float | None


@dataclass(frozen=True)
class Evidence:
    id: str
    text: str
    source: str


@dataclass(frozen=True)
class CompanionReply:
    text: str
    evidence: tuple[Evidence, ...]
    next_action: Literal["none", "show_reminders", "offer_family_contact", "request_human_review"]


@dataclass(frozen=True)
class AudioReply:
    data: bytes
    media_type: str
    synthetic: bool
    consent_id: str | None


@dataclass(frozen=True)
class TrainingSpec:
    model_version: str
    dataset_version: str
    method: Literal["lora", "qlora"]
    rank: int
    epochs: int


@dataclass(frozen=True)
class EvaluationResult:
    evaluation_id: str
    dataset_version: str
    model_version: str
    sample_count: int
    metrics: dict[str, float]


class AsrProvider(Protocol):
    async def transcribe(
        self, context: AuthorizedContext, audio: bytes, media_type: str, dialect_hint: str | None = None
    ) -> Transcript: ...


class ProfessionalRag(Protocol):
    async def retrieve(self, query: str, limit: int) -> tuple[Evidence, ...]: ...


class PersonalMemory(Protocol):
    async def verified_recall(self, context: AuthorizedContext, query: str, limit: int) -> tuple[Evidence, ...]: ...
    async def propose(self, context: AuthorizedContext, source_message_id: str) -> tuple[Evidence, ...]: ...


class AgentOrchestrator(Protocol):
    async def reply(self, context: AuthorizedContext, user_text: str) -> CompanionReply: ...


class ModelProvider(Protocol):
    async def generate(self, text: str, approved_context: tuple[Evidence, ...], model_version: str) -> str: ...


class CompanionTextProvider(Protocol):
    @property
    def configured(self) -> bool: ...

    def generate(
        self, text: str, evidence: list[dict[str, str]], *, role: str, previous_question: str,
        grounded: bool, actor_id: str, elder_id: str, cancelled: Event, before_dispatch: Callable[[], None],
    ) -> "ModelOutput | str | list[str] | dict": ...


class TtsProvider(Protocol):
    async def synthesize(
        self, context: AuthorizedContext, text: str, voice_id: str, consent_id: str | None = None
    ) -> AudioReply: ...


class TrainingProvider(Protocol):
    async def enqueue(self, spec: TrainingSpec) -> str: ...
    async def evaluate(self, model_version: str, dataset_version: str) -> EvaluationResult: ...
