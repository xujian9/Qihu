"""Bounded, content-free session history. Private references are rechecked on read."""

import logging
import re
from datetime import UTC, datetime
from hashlib import sha256
from json import dumps, loads
from time import time_ns
from uuid import uuid4

from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.dependencies.security import redis_call
from app.models.entities import Elder, MemoryFact
from app.services.memory_revision import REVISION
from app.services.personal_memory import fact_scope

RETENTION_SECONDS = 24 * 60 * 60
MAX_HISTORY = 100
CURSOR_PATTERN = r"^[0-9]{16}:[0-9a-f]{32}$"
IDENTIFIER = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
MODALITIES = {"text", "speech", "vision", "image_text", "image_speech"}
INTENTS = {"safety", "memory", "professional", "companion", "plan", "clarification"}
AGENTS = {"safety", "memory", "care", "companion", "care_plan"}
TOOLS = {"dialect_risk_preflight", "p2_risk_preflight", "dialect_contact", "dialect_clarification",
         "wellbeing_check", "dialect_transcript", "transcript_confirmation", "privacy_filter",
         "p3_candidate", "anima_recall", "p2_retrieval", "image_observation", "local_response",
         "companion_provider", "confirmation_boundary", "read_today", "response_boundary",
         "authorized_photo_links", "none"}
STATES = {"ok", "observed", "safety_refused", "direct_answer", "reference_only", "insufficient_evidence",
          "confirmation_required", "needs_clarification", "test_output", "fallback", "clear", "blocked",
          "clarify", "insufficient", "partial", "answered", "read_only", "timeout", "unavailable", "uncertain",
          "unsupported", "test_provider", "needs_clinician", "contact_family", "clarify_symptoms",
          "clarify_transcript", "private_content", "memory_changed", "candidate_pending", "no_candidate",
          "model_unavailable", "model_error", "needs_confirmation", "failed", "call_limit", "token_budget",
          "budget_unavailable", "safety_rejected", "citation_rejected", "invalid_output", "received",
          "reported_confirmed", "pending_confirmation", "legacy_submission", "not_processed", "withheld"}
DELIVERY = {"rule", "fallback", "quota_fallback", "clarification", "vision_observation",
            "verified_extraction", "free_generation", "test_provider"}
ERRORS = {"timeout", "unavailable", "failed", "model_unavailable", "model_error", "call_limit", "token_budget",
          "budget_unavailable", "safety_rejected", "citation_rejected", "invalid_output"}
log = logging.getLogger("uvicorn.error")


def _known(value, choices):
    return value if isinstance(value, str) and value in choices else "other"


def _key(actor_id, elder_id, conversation_id):
    scope = f"{actor_id}:{elder_id}:{conversation_id}".encode()
    return "qihu:session-trace:v1:" + sha256(scope).hexdigest()


def _cutoff(stamp):
    return f"[{stamp - RETENTION_SECONDS * 1_000_000:016d}:"


def _ids(values):
    return [key for key in values[:20] if isinstance(key, str) and IDENTIFIER.fullmatch(key)]


def _project(result, context, revision):
    tasks = context["tasks"][:16]
    referenced = {key for task in tasks for key in _ids(task["evidence_ids"])}
    memory = {item["id"]: item["revision"] for item in context["memory"] if item["id"] in referenced}
    professional = {item["id"] for item in context["professional"] if item["id"] in referenced}
    steps = [{"agent": _known(step["agent"], AGENTS), "tool": _known(step["tool"], TOOLS),
              "status": _known(step["status"], STATES)} for step in context["trace"][:20]]
    reply = context["reply"]
    return {
        "id": reply["id"], "modality": _known(context["modality"], MODALITIES),
        "status": _known(reply["status"], STATES), "delivery": _known(reply["delivery"], DELIVERY),
        "revision": revision, "memory_refs": memory,
        "events": [{"id": event["event_id"], "modality": _known(event["modality"], MODALITIES),
                    "status": _known(event["status"], STATES)}
                   for event in context["perception_events"] if event["status"] != "withheld"],
        "tasks": [{"id": uuid4().hex, "intent": _known(task["intent"], INTENTS),
                   "status": _known(task["status"], STATES),
                   "event_ids": list(dict.fromkeys(_ids(task["request_event_ids"] + task["observation_event_ids"]
                                                          + task["comparison_event_ids"]))),
                   "evidence_ids": [key for key in _ids(task["evidence_ids"]) if key in memory or key in professional]}
                  for task in tasks],
        "steps": steps,
        "errors": sorted({step["status"] for step in steps if step["status"] in ERRORS}
                         | {code for code in (reply["status"], result.get("model_error")) if code in ERRORS}),
    }


def record(request, db, actor_id, elder_id, conversation_id, result):
    if not conversation_id:
        return
    context = result["context"]
    try:
        elder = db.get(Elder, elder_id, populate_existing=True)
        if elder is None:
            return
        trace = _project(result, context, elder.settings.get(REVISION, "initial"))
        stamp = time_ns() // 1000
        key = _key(actor_id, elder_id, conversation_id)
        member = f'{stamp:016d}:{trace["id"]}:' + dumps(trace, ensure_ascii=True, separators=(",", ":"))
        with request.app.state.cache.pipeline() as work:
            work.zadd(key, {member: 0})
            work.zremrangebylex(key, "-", "(" + _cutoff(stamp)[1:])
            work.zremrangebyrank(key, 0, -(MAX_HISTORY + 1))
            work.expire(key, RETENTION_SECONDS)
            work.execute()
    except (RedisError, SQLAlchemyError) as error:
        log.warning("session trace write unavailable request=%s type=%s", context["request_id"], type(error).__name__)


def read(cache, actor_id, elder_id, conversation_id, cursor, size):
    key = _key(actor_id, elder_id, conversation_id)
    upper = f"({cursor}:" if cursor else "+"
    members = redis_call(cache.zrevrangebylex, key, upper, _cutoff(time_ns() // 1000), start=0, num=size + 1)
    traces = []
    next_cursor = None
    for item in members[:size]:
        member = item.decode("ascii") if isinstance(item, bytes) else item
        stamp, request_id, data = member.split(":", 2)
        trace = loads(data)
        trace["at"] = datetime.fromtimestamp(int(stamp) / 1_000_000, UTC).isoformat()
        traces.append(trace)
        if len(members) > size:
            next_cursor = f"{stamp}:{request_id}"
    return traces, next_cursor


def recheck(db, user, elder, traces):
    current = elder.settings.get(REVISION, "initial")
    candidates = {key for item in traces if item["revision"] == current for key in item["memory_refs"]}
    authorized = {}
    if candidates:
        statement = select(MemoryFact.id, MemoryFact.revision).where(
            MemoryFact.elder_id == elder.id, MemoryFact.id.in_(candidates), MemoryFact.status == "confirmed",
            fact_scope(user),
        ).with_for_update()
        authorized = dict(db.execute(statement).all())
    for trace in traces:
        changed = trace.pop("revision") != current
        private = trace.pop("memory_refs")
        trace["authorization"] = "changed" if changed else "current"
        restricted = False
        for task in trace["tasks"]:
            previous = task["evidence_ids"]
            task["evidence_ids"] = [key for key in previous
                                    if key not in private or (not changed and authorized.get(key) == private[key])]
            if len(previous) != len(task["evidence_ids"]):
                task["status"] = "restricted"
                restricted = True
        if restricted:
            for step in trace["steps"]:
                if step["agent"] == "memory":
                    step["status"] = "restricted"
    return traces
