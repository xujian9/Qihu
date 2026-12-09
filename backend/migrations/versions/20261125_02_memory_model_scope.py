"""Separate family display access from model processing consent."""

import sqlalchemy as sa
from alembic import op

revision = "20261125_02"
down_revision = "20261125_01"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("memory_shares", sa.Column("allow_model", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("memory_shares", "allow_model")
