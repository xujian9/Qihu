"""Request-scoped provenance for the shared conversation workflow."""

from dataclasses import dataclass
from time import perf_counter
from typing import Literal

from app.services.personal_memory import SENSITIVE


@dataclass(frozen=True)
class TurnInput:
    request_id: str
    session_id: str
    actor_id: str
    elder_id: str
    text: str
    conversation_id: str | None = None
    modality: Literal["text", "speech", "image_text"] = "text"
    asr: dict | None = None
    image_source: str | None = None

    def public(self, result, timing=None):
        evidence = result.get("evidence", [])
        steps = result.get("agent_trace", {}).get("steps", [])
        return {
            "request_id": self.request_id,
            "conversation_id": self.conversation_id,
            "modality": self.modality,
            "input_provenance": "asr_text" if self.asr else "user_expression",
            "asr": (self.asr if self.asr and result["status"] != "private_content"
                    and not SENSITIVE.search(self.asr["original"]) else None),
            "vision": result.get("vision"),
            "image_source": self.image_source,
            "memory": [{"id": row["id"], "revision": row["revision"], "status": "authorized_at_delivery"}
                       for row in evidence if row["kind"] == "personal"],
            "professional": [{"id": row["id"], "source_url": row.get("source_url"), "locator": row.get("locator")}
                             for row in evidence if row["kind"] == "professional"],
            "tasks": result.get("subquestions", []),
            "safety": ("blocked" if any(s["agent"] == "safety" and s["status"] == "blocked" for s in steps)
                       else "clarification" if any(s["agent"] == "safety" and s["status"] == "clarify" for s in steps)
                       else "checked"),
            "plan": result.get("plan_context"),
            "delivery": delivery_mode(result),
            "trace": steps,
            "timing_ms": timing or {},
        }


def delivery_mode(result):
    if visual := result.get("vision"):
        return {"test_provider": "test_provider", "observed": "vision_observation"}.get(
            visual["status"], "fallback" if visual["status"] in {"unavailable", "uncertain"} else "rule",
        )
    if result.get("model_error") in {"call_limit", "token_budget", "budget_unavailable"}:
        return "quota_fallback"
    if result.get("model_error"):
        return "fallback"
    if result.get("citation_status") == "verified":
        return "verified_extraction"
    return "free_generation" if result.get("generated") else "rule"


def elapsed_ms(started):
    return round((perf_counter() - started) * 1000, 2)
