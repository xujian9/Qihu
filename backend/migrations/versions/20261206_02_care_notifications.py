"""Persist care reminder deliveries and browser opt-in."""

import sqlalchemy as sa
from alembic import op

revision = "20261206_02"
down_revision = "20261206_01"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "care_push_devices",
        sa.Column("elder_id", sa.String(36), sa.ForeignKey("elders.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_id", sa.String(36), nullable=False),
        sa.Column("generation", sa.String(36), nullable=False),
        sa.Column("endpoint", sa.String(2048), nullable=False),
        sa.Column("p256dh", sa.String(88), nullable=False),
        sa.Column("auth", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "care_notices",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("care_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("slot", sa.String(24), nullable=False),
        sa.Column("plan_revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(40)),
        sa.Column("due_at", sa.DateTime(), nullable=False),
        sa.Column("next_attempt", sa.DateTime(), nullable=False),
        sa.Column("claimed_at", sa.DateTime()),
        sa.Column("generation", sa.String(36)),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("plan_id", "day", "slot"),
    )
    op.create_index("ix_care_notice_work", "care_notices", ["status", "next_attempt"])
    op.create_index("ix_care_plans_reminder_schedule", "care_plans", ["status", "reminder", "start_day", "at"])


def downgrade():
    op.drop_index("ix_care_plans_reminder_schedule", table_name="care_plans")
    op.drop_table("care_notices")
    op.drop_table("care_push_devices")
