from collections import defaultdict
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import (
    Alert,
    AuditLog,
    CareEvent,
    Conversation,
    Device,
    Elder,
    FamilyRelation,
    MemoryCandidate,
    MemoryFact,
    Reminder,
    User,
    VoiceConsent,
)
from app.services.clock import CARE_TZ, local_day, local_stamp
from app.services.personal_memory import candidate_scope, fact_scope, public_memory, restrict_family_activity

DEFAULT_SETTINGS = {
    "retainDays": 90,
    "email": False,
    "appNotice": False,
    "voice": "温和女声",
    "speechDialect": "",
    "deletionRequested": False,
    "maintenance": False,
}


def activity(db: Session, elder_id: str):
    days = [local_day() - timedelta(days=offset) for offset in range(27, -1, -1)]
    start = datetime.combine(days[0], time.min, CARE_TZ).astimezone(UTC).replace(tzinfo=None)
    minutes = defaultdict(int)
    events = db.execute(
        select(CareEvent.created_at, CareEvent.activity_minutes).where(
            CareEvent.elder_id == elder_id,
            CareEvent.created_at >= start,
            CareEvent.category == "activity",
        )
    )
    for occurred, length in events:
        minutes[occurred.replace(tzinfo=UTC).astimezone(CARE_TZ).date()] += length
    return [{"date": day.isoformat(), "activity": minutes[day], "companion": 0} for day in days] if minutes else []


def serialize_memories(db: Session, elder_id: str, user: User):
    def source_fields(item):
        record = public_memory(db, user, item)
        return {
            "sourceKind": record.source_kind,
            "sourceAt": record.source_at.isoformat() + "Z" if record.source_at else None,
            "sourceExcerpt": record.source_excerpt,
        }

    confirmed = (
        select(MemoryFact, User.display_name)
        .outerjoin(User, MemoryFact.confirmed_by == User.id)
        .where(MemoryFact.elder_id == elder_id, fact_scope(user))
    )
    facts = [
        {
            "id": item.id,
            "title": item.title,
            "content": item.content,
            "category": item.category,
            "author": name or "家属",
            "status": "已核实" if item.status == "confirmed" else "已撤回",
            **source_fields(item),
            "history": [{"at": item.confirmed_at.isoformat() + "Z", "actor": name or "家属", "action": "已核实"}],
        }
        for item, name in db.execute(confirmed.order_by(MemoryFact.created_at.desc()))
    ]
    pending = (
        select(MemoryCandidate, User.display_name)
        .outerjoin(User, MemoryCandidate.author_id == User.id)
        .where(
            MemoryCandidate.elder_id == elder_id,
            MemoryCandidate.status == "pending",
            candidate_scope(user),
        )
    )
    return facts + [
        {
            "id": item.id,
            "title": item.title,
            "content": item.content,
            "category": item.category,
            "author": name or "家属",
            "status": "待核实",
            **source_fields(item),
            "history": [{"at": item.created_at.isoformat() + "Z", "actor": name or "家属", "action": "新增"}],
        }
        for item, name in db.execute(pending.order_by(MemoryCandidate.created_at.desc()))
    ]


def serialize_activity(db: Session, elder_id: str, user: User):
    events = list(
        db.scalars(
            select(CareEvent).where(CareEvent.elder_id == elder_id).order_by(CareEvent.created_at.desc()).limit(20)
        )
    )
    start = datetime.combine(local_day(), time.min, CARE_TZ).astimezone(UTC).replace(tzinfo=None)
    session_count = db.scalar(
        select(func.count())
        .select_from(Conversation)
        .where(
            Conversation.elder_id == elder_id,
            Conversation.started_by == user.id,
            Conversation.created_at >= start,
            Conversation.created_at < start + timedelta(days=1),
        )
    )
    alerts = db.execute(
        select(Alert, CareEvent)
        .join(CareEvent)
        .where(CareEvent.elder_id == elder_id)
        .order_by(Alert.created_at.desc(), Alert.id)
    )
    audit_query = (
        select(AuditLog, User.display_name)
        .outerjoin(User, AuditLog.actor_id == User.id)
        .where(AuditLog.elder_id == elder_id)
        .where(restrict_family_activity(user))
        .order_by(AuditLog.created_at.desc())
        .limit(40)
    )
    return {
        "careRecords": [
            {
                "id": item.id,
                "title": item.title,
                "detail": item.detail,
                "time": local_stamp(item.created_at),
                "level": item.severity,
            }
            for item in events
        ],
        "alerts": [
            {
                "id": item.id,
                "title": event.title,
                "detail": event.detail,
                "time": local_stamp(event.created_at),
                "level": event.severity,
                "status": "已确认" if item.status == "acknowledged" else "待确认",
                "resolution": item.resolution,
                "confirmedAt": local_stamp(item.acknowledged_at) if item.acknowledged_at else None,
            }
            for item, event in alerts
        ],
        "trends": activity(db, elder_id),
        "todayConversations": session_count,
        "audit": [
            {"id": item.id, "actor": name or "系统", "time": local_stamp(item.created_at), "action": item.action}
            for item, name in db.execute(audit_query)
            if user.role == "family"
        ],
    }


def workspace(db: Session, user: User, elder: Elder | None):
    view = {
        key: []
        for key in (
            "contacts",
            "reminders",
            "alerts",
            "sensors",
            "sensorEvents",
            "memories",
            "documents",
            "chats",
            "agents",
            "traces",
            "datasets",
            "models",
            "runs",
            "consents",
            "recordings",
            "audit",
            "users",
            "trends",
            "careRecords",
        )
    }
    view.update(
        person={"name": "", "age": None, "home": "", "preferences": "", "plan": ""},
        preferences=DEFAULT_SETTINGS,
        todayConversations=0,
    )
    if elder is None:
        if user.role == "admin":
            role_labels = {"elder": "老人", "family": "家属", "admin": "管理员"}
            view["users"] = [
                {
                    "id": item.id,
                    "name": item.display_name or item.username,
                    "role": role_labels.get(item.role, item.role),
                    "enabled": item.enabled,
                }
                for item in db.scalars(select(User).order_by(User.created_at.desc(), User.id).limit(100))
            ]
            actors = {u.id: (u.display_name or u.username) for u in db.scalars(select(User))}
            view["audit"] = [
                {
                    "id": entry.id,
                    "actor": actors.get(entry.actor_id, "系统") if entry.actor_id else "系统",
                    "action": entry.action,
                    "target": entry.resource_id or "系统",
                    "at": local_stamp(entry.created_at),
                }
                for entry in db.scalars(
                    select(AuditLog).where(AuditLog.elder_id.is_(None)).order_by(AuditLog.created_at.desc(), AuditLog.id).limit(50)
                )
            ]
        return view
    # Imported here to keep the compatibility projection separate from the REST router.
    from app.api.care import reminders_with_completion
    from app.api.resources import consent_record

    family = user.role == "family"
    view["person"] = {
        "name": elder.display_name,
        "age": elder.age,
        "home": elder.home,
        "preferences": elder.preferences,
        "plan": elder.care_plan,
    }
    view["preferences"] = {key: elder.settings.get(key, default) for key, default in DEFAULT_SETTINGS.items()}
    view["contacts"] = [
        {
            "id": item.id,
            "name": item.name,
            "relation": item.relation,
            "phone": item.phone,
            "permission": item.permission if item.user_id else "contact",
        }
        for item in db.scalars(
            select(FamilyRelation)
            .where(
                FamilyRelation.elder_id == elder.id,
                FamilyRelation.revoked_at.is_(None),
                (FamilyRelation.permission != "self") | (FamilyRelation.user_id.is_(None) & family),
            )
            .order_by(FamilyRelation.created_at, FamilyRelation.id)
        )
    ]
    view["reminders"] = [
        {
            "id": item.id,
            "title": item.title,
            "kind": item.kind,
            "time": item.scheduled_time.strftime("%H:%M"),
            "done": status == "done",
        }
        for item, status in db.execute(
            reminders_with_completion(elder.id, local_day()).where(Reminder.enabled.is_(True))
        )
    ]
    view["memories"] = serialize_memories(db, elder.id, user)
    if family:
        view.update(serialize_activity(db, elder.id, user))
        view["sensors"] = [
            {
                "id": item.id,
                "name": item.name,
                "channel": item.kind,
                "enabled": item.enabled,
                "description": "设备档案 · 实时采集待接入",
            }
            for item in db.scalars(select(Device).where(Device.elder_id == elder.id))
        ]
        status = {"pending": "待授权", "revoked": "已撤销", "granted": "已授权", "expired": "已过期"}
        view["consents"] = [
            {
                "id": item.id,
                "speaker": item.speaker,
                "scope": item.purpose,
                "expires": item.expires_on,
                "status": status[consent_record(item).status],
            }
            for item in db.scalars(
                select(VoiceConsent).where(VoiceConsent.elder_id == elder.id).order_by(VoiceConsent.created_at.desc())
            )
        ]
    return view
