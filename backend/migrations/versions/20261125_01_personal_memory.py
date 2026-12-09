"""Add personal memory scopes and durable index synchronization state."""

import sqlalchemy as sa
from alembic import op

revision = "20261125_01"
down_revision = "20261123_01"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("memory_candidates") as table:
        table.add_column(sa.Column("source_kind", sa.String(24), nullable=False, server_default="manual"))
        table.add_column(sa.Column("source_excerpt", sa.Text()))
        table.add_column(sa.Column("source_at", sa.DateTime()))
    with op.batch_alter_table("memory_facts") as table:
        table.add_column(sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
    op.create_table(
        "memory_shares",
        sa.Column("fact_id", sa.String(36), sa.ForeignKey("memory_facts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("relation_id", sa.String(36), sa.ForeignKey("family_relations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("fact_revision", sa.Integer(), nullable=False),
    )
    op.create_table(
        "personal_memory_indexes",
        sa.Column("elder_id", sa.String(36), primary_key=True),
        sa.Column("vault_id", sa.String(36), nullable=False, unique=True),
        sa.Column("dirty", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_personal_memory_indexes_dirty", "personal_memory_indexes", ["dirty"])


def downgrade():
    op.drop_table("personal_memory_indexes")
    op.drop_table("memory_shares")
    with op.batch_alter_table("memory_facts") as table:
        table.drop_column("revision")
    with op.batch_alter_table("memory_candidates") as table:
        table.drop_column("source_at")
        table.drop_column("source_excerpt")
        table.drop_column("source_kind")
