from datetime import date, datetime, time

from sqlalchemy import JSON, ForeignKey, Index, String, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.entities import Identified, Stamped


class CarePlan(Identified, Stamped, Base):
    __tablename__ = "care_plans"
    __table_args__ = (
        UniqueConstraint("elder_id", "creator_id", "request_key"),
        Index("ix_care_plans_elder_status", "elder_id", "status"),
        Index("ix_care_plans_reminder_schedule", "status", "reminder", "start_day", "at"),
    )
    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"))
    creator_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    authorized_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    request_key: Mapped[str] = mapped_column(String(36))
    request_digest: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(24))
    start_day: Mapped[date]
    at: Mapped[time] = mapped_column(Time)
    repeat: Mapped[str] = mapped_column(String(12))
    reminder: Mapped[bool]
    revision: Mapped[int] = mapped_column(default=1)
    trace: Mapped[list] = mapped_column(JSON)


class CareTask(Stamped, Base):
    __tablename__ = "care_tasks"
    plan_id: Mapped[str] = mapped_column(ForeignKey("care_plans.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(16))
    shared: Mapped[bool] = mapped_column(default=False)
    revision: Mapped[int] = mapped_column(default=1)
    snooze_until: Mapped[datetime | None]


class CareTaskEvent(Identified, Base):
    __tablename__ = "care_task_events"
    __table_args__ = (
        Index("ix_care_task_events_plan_time", "plan_id", "created_at"),
        UniqueConstraint("plan_id", "day", "request_key"),
    )
    plan_id: Mapped[str] = mapped_column(ForeignKey("care_plans.id", ondelete="CASCADE"))
    day: Mapped[date]
    action: Mapped[str] = mapped_column(String(16))
    request_key: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime]
