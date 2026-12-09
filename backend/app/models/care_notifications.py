from datetime import date, datetime

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.entities import Identified, Stamped


class CarePushDevice(Stamped, Base):
    __tablename__ = "care_push_devices"

    elder_id: Mapped[str] = mapped_column(ForeignKey("elders.id", ondelete="CASCADE"), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    device_id: Mapped[str] = mapped_column(String(36))
    generation: Mapped[str] = mapped_column(String(36))
    endpoint: Mapped[str] = mapped_column(String(2048))
    p256dh: Mapped[str] = mapped_column(String(88))
    auth: Mapped[str] = mapped_column(String(24))


class CareNotice(Identified, Stamped, Base):
    __tablename__ = "care_notices"
    __table_args__ = (
        UniqueConstraint("plan_id", "day", "slot"),
        Index("ix_care_notice_work", "status", "next_attempt"),
    )

    plan_id: Mapped[str] = mapped_column(ForeignKey("care_plans.id", ondelete="CASCADE"))
    day: Mapped[date]
    slot: Mapped[str] = mapped_column(String(24))
    plan_revision: Mapped[int]
    status: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(String(40))
    due_at: Mapped[datetime]
    next_attempt: Mapped[datetime]
    claimed_at: Mapped[datetime | None]
    generation: Mapped[str | None] = mapped_column(String(36))
    attempts: Mapped[int] = mapped_column(default=0)

