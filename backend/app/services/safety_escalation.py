"""Privacy-preserving safety escalation: link elder multimodal urgent triage to family CareEvent + Alert."""

import logging
from typing import Literal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.entities import Alert, CareEvent, User
from app.repositories.ownership import audit

log = logging.getLogger("uvicorn.error")

MODALITY_LABELS: dict[str, str] = {
    "text": "文字对话",
    "voice": "语音输入",
    "image": "图片交流",
}


def record_safety_triage_event(
    db: Session,
    elder_id: str,
    actor_id: str,
    modality: Literal["text", "voice", "image"],
    request_id: str = "",
) -> str | None:
    """Create a sanitized high-priority CareEvent + pending Alert for family review.

    Never stores raw private conversation or ASR transcript text in CareEvent.detail.
    Swallows DB errors so urgent safety replies to the elder are never blocked.
    """
    label = MODALITY_LABELS.get(modality, "多模态输入")
    trace_tag = f"（追踪编号：{request_id[:12]}）" if request_id else ""
    try:
        actor = db.get(User, actor_id)
        if not actor or actor.role != "elder":
            return None
        event = CareEvent(
            elder_id=elder_id,
            actor_id=actor_id,
            title="老人端触发紧急健康分流",
            detail=f"老人端通过{label}触发独立安全分流，系统已提示立即联系当地急救或身边人员，请家属尽快核实老人安全{trace_tag}。",
            category="safety",
            activity_minutes=0,
            severity="优先",
            source=f"multimodal_{modality}"[:24],
        )
        db.add(event)
        db.flush()
        db.add(Alert(care_event_id=event.id, status="pending"))
        audit(db, actor, elder_id, "safety.triage_alert", event.id)
        db.commit()
        return event.id
    except SQLAlchemyError as exc:
        db.rollback()
        log.warning("safety escalation record skipped type=%s", type(exc).__name__)
        return None
