"""Local, best-effort intent comparison. This module cannot select tools."""

import logging
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from time import perf_counter
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

log = logging.getLogger("uvicorn.error")
IntentLabel = Literal["companion", "family_memory", "care_info", "urgent_help", "unknown", "care_plan"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LocalIntentArtifact(Contract):
    base_model: str = Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", max_length=120)
    base_revision: str = Field(pattern=r"^[a-f0-9]{40}$")
    adapter_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    model_version: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,64}$")
    data_version: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,64}$")


class IntentInput(Contract):
    text: str = Field(min_length=1, max_length=300, repr=False)
    role: Literal["elder", "family"]
    locale: Literal["zh-CN", "yue-HK"] = "zh-CN"
    has_followup_context: bool = False


class IntentScore(Contract):
    label: IntentLabel
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)


class IntentPrediction(Contract):
    intents: tuple[IntentScore, ...] = Field(min_length=1, max_length=5)
    latency_ms: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def unique_labels(self):
        if len({entry.label for entry in self.intents}) != len(self.intents):
            raise ValueError("duplicate intent labels")
        return self


class IntentProvider(Protocol):
    @property
    def artifact(self) -> LocalIntentArtifact: ...

    def predict(self, data: IntentInput, *, timeout_seconds: float) -> IntentPrediction: ...


class IntentShadow:
    def __init__(self, provider: IntentProvider, *, confidence: float, timeout: float):
        self.provider = provider
        self.artifact = LocalIntentArtifact.model_validate(provider.artifact)
        self.confidence = confidence
        self.timeout = timeout
        self.slots = BoundedSemaphore(2)
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="intent-shadow")

    def submit(self, data: IntentInput, rule_labels: tuple[IntentLabel, ...], request_id: str):
        # No queued private text when the local provider is slow.
        if not self.slots.acquire(blocking=False):
            log.info("intent shadow request=%s outcome=busy", request_id)
            return
        try:
            task = self.executor.submit(self.compare, data, rule_labels, request_id)
        except RuntimeError:
            self.slots.release()
            return
        task.add_done_callback(lambda _: self.slots.release())

    def compare(self, data: IntentInput, rule_labels: tuple[IntentLabel, ...], request_id: str):
        started = perf_counter()
        chosen = set()
        try:
            prediction = IntentPrediction.model_validate(self.provider.predict(data, timeout_seconds=self.timeout))
            if perf_counter() - started >= self.timeout:
                outcome = "timeout"
            else:
                thresholded = {item.label for item in prediction.intents if item.confidence >= self.confidence}
                chosen = thresholded if "unknown" not in thresholded else set()
                outcome = "compared" if chosen else "low_confidence"
        except TimeoutError:
            outcome = "timeout"
        except Exception:
            # Provider errors can embed the original input. Only log a fixed outcome.
            outcome = "provider_error"
        scores = ",".join(f"{entry.label}:{entry.confidence:.3f}" for entry in prediction.intents) if outcome in {
            "compared", "low_confidence",
        } else "-"
        log.info(
            "intent shadow request=%s outcome=%s model=%s data=%s latency_ms=%.2f "
            "rules=%s suggested=%s missing=%s extra=%s confidence=%s",
            request_id, outcome, self.artifact.model_version, self.artifact.data_version,
            (perf_counter() - started) * 1000, ",".join(sorted(rule_labels)), ",".join(sorted(chosen)),
            ",".join(sorted(set(rule_labels) - chosen)) if outcome == "compared" else "-",
            ",".join(sorted(chosen - set(rule_labels))) if outcome == "compared" else "-", scores,
        )

    def close(self):
        self.executor.shutdown(wait=False, cancel_futures=True)
