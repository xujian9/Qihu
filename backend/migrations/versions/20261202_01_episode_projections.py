"""Durable consolidation of confirmed personal memories."""

import sqlalchemy as sa
from alembic import op

revision = "20261202_01"
down_revision = "20261125_02"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "episode_projections",
        sa.Column("elder_id", sa.String(36), sa.ForeignKey("elders.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("pending", sa.Boolean(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt", sa.DateTime(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("entries", sa.JSON(), nullable=False),
    )
    op.create_index("ix_episode_projections_next_attempt", "episode_projections", ["next_attempt"])
    op.execute(sa.text(
        "INSERT INTO episode_projections (elder_id, pending, attempts, next_attempt, digest, entries) "
        "SELECT DISTINCT elder_id, 1, 0, CURRENT_TIMESTAMP, '', '[]' FROM memory_facts WHERE status='confirmed'"
    ))


def downgrade():
    op.drop_table("episode_projections")
