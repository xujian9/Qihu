from datetime import UTC, date, datetime, time
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Identified:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))


class Created:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Stamped(Created):
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class User(Identified, Stamped, Base):
    __tablename__ = "users"
    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str] = mapped_column(String(60))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class Elder(Identified, Stamped, Base):
    __tablename__ = "elders"
    display_name: Mapped[str] = mapped_column(String(60))
    age: Mapped[int | None]
    birth_date: Mapped[date | None] = mapped_column(Date)
    home: Mapped[str] = mapped_column(String(120), default="居家照护")
    preferences: Mapped[str] = mapped_column(Text, default="")
    care_plan: Mapped[str] = mapped_column(Text, default="")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)


class FamilyRelation(Identified, Stamped, Base):
    __tablename__ = "family_relations"
    __table_args__ = (
        UniqueConstraint("elder_id", "user_id"),
        Index("ix_family_access", "user_id", "revoked_at"),
    )
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    relation: Mapped[str] = mapped_column(String(36))
    phone: Mapped[str] = mapped_column(String(32), default="")
    permission: Mapped[str] = mapped_column(String(16), default="contact")
    revoked_at: Mapped[datetime | None]
    invite_digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    invite_expires_at: Mapped[datetime | None]

    @property
    def linked(self):
        return self.user_id is not None


class Reminder(Identified, Stamped, Base):
    __tablename__ = "reminders"
    __table_args__ = (Index("ix_reminders_elder_time", "elder_id", "scheduled_time"),)
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"))
    creator_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20))
    scheduled_time: Mapped[time] = mapped_column(Time)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class ReminderRecord(Identified, Stamped, Base):
    __tablename__ = "reminder_records"
    __table_args__ = (UniqueConstraint("reminder_id", "scheduled_date"),)
    reminder_id: Mapped[str] = mapped_column(ForeignKey("reminders.id", ondelete="CASCADE"))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    scheduled_date: Mapped[date]
    status: Mapped[str] = mapped_column(String(12))
    acknowledged_at: Mapped[datetime | None]


class Conversation(Identified, Created, Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_elder_time", "elder_id", "created_at"),)
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"))
    started_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    ended_at: Mapped[datetime | None]


class ConversationMessage(Identified, Created, Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (Index("ix_messages_conversation_time", "conversation_id", "created_at"),)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(String(32), default="human")


class MemoryCandidate(Identified, Stamped, Base):
    __tablename__ = "memory_candidates"
    __table_args__ = (Index("ix_candidate_elder_status", "elder_id", "status"),)
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"))
    author_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    source_message_id: Mapped[str | None] = mapped_column(ForeignKey("conversation_messages.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(24))
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    source_kind: Mapped[str] = mapped_column(String(24), default="manual")
    source_excerpt: Mapped[str | None] = mapped_column(Text)
    source_at: Mapped[datetime | None]


class MemoryFact(Identified, Stamped, Base):
    __tablename__ = "memory_facts"
    __table_args__ = (Index("ix_facts_elder_status", "elder_id", "status"),)
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"))
    candidate_id: Mapped[str | None] = mapped_column(
        ForeignKey("memory_candidates.id", ondelete="SET NULL"), unique=True
    )
    confirmed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(24))
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="confirmed")
    confirmed_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    revoked_at: Mapped[datetime | None]
    revision: Mapped[int] = mapped_column(Integer, default=1)


class MemoryShare(Created, Base):
    __tablename__ = "memory_shares"

    fact_id: Mapped[str] = mapped_column(ForeignKey("memory_facts.id", ondelete="CASCADE"), primary_key=True)
    relation_id: Mapped[str] = mapped_column(ForeignKey("family_relations.id", ondelete="CASCADE"), primary_key=True)
    fact_revision: Mapped[int] = mapped_column(Integer)
    allow_model: Mapped[bool] = mapped_column(Boolean, default=False)


class PersonalMemoryIndex(Base):
    __tablename__ = "personal_memory_indexes"

    # Deliberately survives elder deletion until the private on-disk index is cleaned up.
    elder_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    vault_id: Mapped[str] = mapped_column(String(36), unique=True, default=lambda: str(uuid4()))
    dirty: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class EpisodeProjection(Base):
    __tablename__ = "episode_projections"
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"), primary_key=True)
    pending: Mapped[bool] = mapped_column(Boolean, default=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    digest: Mapped[str] = mapped_column(String(64), default="")
    entries: Mapped[list] = mapped_column(JSON, default=list)


class CareEvent(Identified, Stamped, Base):
    __tablename__ = "care_events"
    __table_args__ = (Index("ix_events_elder_time", "elder_id", "created_at"),)
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(120))
    detail: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(32), default="observation")
    activity_minutes: Mapped[int] = mapped_column(default=0)
    severity: Mapped[str] = mapped_column(String(24))
    source: Mapped[str] = mapped_column(String(24), default="family")


class Alert(Identified, Stamped, Base):
    __tablename__ = "alerts"
    care_event_id: Mapped[str] = mapped_column(ForeignKey("care_events.id", ondelete="CASCADE"), unique=True)
    acknowledged_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    acknowledged_at: Mapped[datetime | None]
    resolution: Mapped[str] = mapped_column(Text, default="")


class FamilyPhoto(Identified, Stamped, Base):
    __tablename__ = "family_photos"
    __table_args__ = (Index("ix_photos_elder_home", "elder_id", "is_home"),)
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"))
    uploader_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    confirmed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    confirmed_at: Mapped[datetime | None]
    title: Mapped[str] = mapped_column(String(120))
    taken_on: Mapped[date | None]
    story: Mapped[str] = mapped_column(Text, default="")
    is_home: Mapped[bool] = mapped_column(Boolean, default=False)
    byte_size: Mapped[int] = mapped_column(default=0)


class PhotoObject(Base):
    __tablename__ = "photo_objects"
    photo_id: Mapped[str] = mapped_column(ForeignKey("family_photos.id", ondelete="CASCADE"), primary_key=True)
    payload: Mapped[bytes] = mapped_column(LargeBinary().with_variant(MEDIUMBLOB, "mysql"))


class PhotoPerson(Identified, Created, Base):
    __tablename__ = "photo_people"
    photo_id: Mapped[str] = mapped_column(ForeignKey("family_photos.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    relation: Mapped[str] = mapped_column(String(36))
    position: Mapped[int]


class PhotoMemoryLink(Base):
    __tablename__ = "photo_memory_links"
    photo_id: Mapped[str] = mapped_column(ForeignKey("family_photos.id", ondelete="CASCADE"), primary_key=True)
    fact_id: Mapped[str] = mapped_column(ForeignKey("memory_facts.id", ondelete="CASCADE"), primary_key=True)


class VoiceConsent(Identified, Stamped, Base):
    __tablename__ = "voice_consents"
    __table_args__ = (Index("ix_consent_elder_status", "elder_id", "status"),)
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"))
    speaker_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    requested_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    speaker: Mapped[str] = mapped_column(String(60))
    purpose: Mapped[str] = mapped_column(String(180))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    expires_on: Mapped[date]
    granted_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class Device(Identified, Stamped, Base):
    __tablename__ = "devices"
    __table_args__ = (Index("ix_devices_elder_kind", "elder_id", "kind"),)
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(24))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_seen_at: Mapped[datetime | None]


class AuditLog(Identified, Created, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_elder_time", "elder_id", "created_at"),)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    elder_id: Mapped[str | None] = mapped_column(ForeignKey("elders.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(80))
    resource_id: Mapped[str | None] = mapped_column(String(36))
