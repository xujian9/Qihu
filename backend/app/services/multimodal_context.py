"""Request-scoped provenance for the shared conversation workflow."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import perf_counter
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.services.personal_memory import SENSITIVE


def delivered_tasks(result, events):
    """Bind final task records to sources that survived delivery checks."""
    evidence = result.get("evidence", [])
    allowed_refs = {
        "memory": {row["id"] for row in evidence if row["kind"] == "personal"},
        "professional": {row["id"] for row in evidence if row["kind"] == "professional"},
    }
    plan = result.get("plan_context") or {}
    read_items = [row["id"] for row in plan["items"]] if plan.get("status") == "read_only" else []
    request_ids = [event["event_id"] for event in events
                   if event["modality"] != "vision" and event["status"] != "withheld"]
    observed_ids = [event["event_id"] for event in events
                    if event["modality"] == "vision" and event["status"] == "observed"]
    tasks = []
    for task in result.get("subquestions", []):
        intent = task["intent"]
        completed = task["status"] in {"direct_answer", "reference_only"}
        visible = allowed_refs.get(intent, set()) if completed else set()
        references = [key for key in task["evidence_ids"] if key in visible]
        vision_use = result.get("_vision_task_uses", {}).get(task["id"])
        tasks.append({
            **task,
            "status": "insufficient_evidence" if completed and intent in allowed_refs and not references
            else task["status"],
            "evidence_ids": references,
            "request_event_ids": request_ids,
            "observation_event_ids": observed_ids if vision_use in {"observation", "consistent"} and completed else [],
            "comparison_event_ids": request_ids + observed_ids
            if vision_use in {"comparison", "consistent"} and request_ids and observed_ids else [],
            "plan_item_ids": read_items if completed and intent == "plan" else [],
        })
    return tasks


class PerceptionEvent(BaseModel):
    """Delivery view of a perception event scoped by its authenticated TurnInput."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: str
    modality: Literal["text", "speech", "vision"]
    source: Literal["user_text", "browser", "server", "unspecified", "family_photo", "image_file"]
    occurred_at: datetime
    valid_until: datetime
    authorization: Literal["current_turn"]
    provenance: Literal["user_expression", "asr_text", "model_inference", "test_provider", "no_inference"]
    status: Literal["received", "reported_confirmed", "pending_confirmation", "legacy_submission",
                    "observed", "uncertain", "unavailable", "unsupported", "test_provider",
                    "not_processed", "withheld", "safety_rejected"]
    risk: Literal["rule_escalated", "clarification", "privacy_blocked", "not_flagged"]
    confidence: float | None = Field(default=None, ge=0, le=1)
    evidence_ref: Literal["context.asr", "context.vision"] | None = None


@dataclass(frozen=True)
class TurnInput:
    request_id: str
    session_id: str
    actor_id: str
    elder_id: str
    text: str
    conversation_id: str | None = None
    modality: Literal["text", "speech", "image_text", "image_speech"] = "text"
    asr: dict | None = None
    image_source: Literal["family_photo", "image_file"] | None = None
    received_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    input_event_id: str = field(default_factory=lambda: uuid4().hex)
    image_event_id: str = field(default_factory=lambda: uuid4().hex)

    def perception(self, result, public_asr):
        delivered_at = max(datetime.now(UTC), self.received_at)
        response_status = result["status"]
        risk = {
            "needs_clinician": "rule_escalated",
            "contact_family": "clarification",
            "clarify_symptoms": "clarification",
            "clarify_transcript": "clarification",
            "private_content": "privacy_blocked",
        }.get(response_status, "not_flagged")
        common = {"valid_until": delivered_at, "authorization": "current_turn", "risk": risk}
        status = "received"
        source = "user_text"
        if self.asr:
            source = self.asr["source"]
            status = "reported_confirmed" if self.asr["confirmed"] else "pending_confirmation"
            if self.asr.get("confirmation_origin") == "legacy_submission":
                status = "legacy_submission"
        if response_status == "private_content" or (self.asr and public_asr is None):
            status = "withheld"
        events = [PerceptionEvent(
            event_id=self.input_event_id, modality="speech" if self.asr else "text",
            source=source, occurred_at=self.received_at,
            provenance="asr_text" if self.asr else "user_expression",
            status=status, evidence_ref="context.asr" if public_asr else None, **common,
        )]
        if self.image_source:
            vision = result.get("vision")
            if result.get("model_error") == "safety_rejected":
                status = "safety_rejected"
            else:
                status = vision["status"] if vision else "not_processed"
            provenance = "no_inference"
            if status == "test_provider":
                provenance = "test_provider"
            elif status == "observed" or (status == "uncertain" and vision["model"] and vision["reason"] not in
                                          {"too_small", "too_dark", "no_structure", "insufficient_detail"}):
                provenance = "model_inference"
            events.append(PerceptionEvent(
                event_id=self.image_event_id, modality="vision", source=self.image_source,
                occurred_at=delivered_at if vision else self.received_at,
                provenance=provenance,
                status=status, evidence_ref="context.vision" if vision and status != "safety_rejected" else None,
                **common,
            ))
        return [event.model_dump(mode="json") for event in events]

    def public(self, result, timing=None):
        evidence = result.get("evidence", [])
        steps = result.get("agent_trace", {}).get("steps", [])
        public_asr = (self.asr if self.asr and result["status"] != "private_content"
                      and not SENSITIVE.search(self.asr["original"]) else None)
        events = self.perception(result, public_asr)
        tasks = delivered_tasks(result, events)
        vision = result.get("vision")
        if vision is not None and self.image_source:
            vision = {**vision, "provenance": events[-1]["provenance"]}
        delivery = delivery_mode(result)
        return {
            "request_id": self.request_id,
            "conversation_id": self.conversation_id,
            "modality": self.modality,
            "input_provenance": "asr_text" if self.asr else "user_expression",
            "asr": public_asr,
            "vision": vision,
            "image_source": self.image_source,
            "memory": [{"id": row["id"], "revision": row["revision"], "status": "authorized_at_delivery"}
                       for row in evidence if row["kind"] == "personal"],
            "professional": [{"id": row["id"], "source_url": row.get("source_url"), "locator": row.get("locator")}
                             for row in evidence if row["kind"] == "professional"],
            "tasks": tasks,
            "safety": ("blocked" if any(s["agent"] == "safety" and s["status"] == "blocked" for s in steps)
                       else "clarification" if any(s["agent"] == "safety" and s["status"] == "clarify" for s in steps)
                       else "checked"),
            "plan": result.get("plan_context"),
            "delivery": delivery,
            "reply": {"id": self.request_id, "status": result["status"], "delivery": delivery,
                      "task_ids": [task["id"] for task in tasks]},
            "trace": steps,
            "timing_ms": timing or {},
            "perception_version": 1,
            "perception_events": events,
            **({"fusion": {**result["fusion"], "event_ids": [event["event_id"] for event in events]}}
               if result.get("fusion") else {}),
        }


def delivery_mode(result):
    if result["status"] == "needs_confirmation":
        return "clarification"
    if visual := result.get("vision"):
        return {"test_provider": "test_provider", "observed": "vision_observation"}.get(
            visual["status"], "fallback" if visual["status"] in {"unavailable", "uncertain"} else "rule",
        )
    if result.get("model_error") in {"call_limit", "token_budget", "budget_unavailable"}:
        return "quota_fallback"
    if result.get("model_error") or result["status"] in {"model_unavailable", "model_error", "memory_changed"}:
        return "fallback"
    if result.get("citation_status") == "verified":
        return "verified_extraction"
    return "free_generation" if result.get("generated") else "rule"


def elapsed_ms(started):
    return round((perf_counter() - started) * 1000, 2)
