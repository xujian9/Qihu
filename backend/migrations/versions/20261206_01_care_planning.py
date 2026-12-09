"""Persist care plans, daily task outcomes and idempotent actions."""

import sqlalchemy as sa
from alembic import op

revision = "20261206_01"
down_revision = "20261202_01"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "care_plans",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("elder_id", sa.String(36), sa.ForeignKey("elders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("creator_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("authorized_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("request_key", sa.String(36), nullable=False),
        sa.Column("request_digest", sa.String(64), nullable=False),
        sa.Column("title", sa.String(60), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("start_day", sa.Date(), nullable=False),
        sa.Column("at", sa.Time(), nullable=False),
        sa.Column("repeat", sa.String(12), nullable=False),
        sa.Column("reminder", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("trace", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("elder_id", "creator_id", "request_key"),
    )
    op.create_index("ix_care_plans_elder_status", "care_plans", ["elder_id", "status"])
    op.create_table(
        "care_tasks",
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("care_plans.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("title", sa.String(60), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("snooze_until", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "care_task_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("care_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("plan_id", "day", "request_key"),
    )
    op.create_index("ix_care_task_events_plan_time", "care_task_events", ["plan_id", "created_at"])


def downgrade():
    op.drop_table("care_task_events")
    op.drop_table("care_tasks")
    op.drop_table("care_plans")
