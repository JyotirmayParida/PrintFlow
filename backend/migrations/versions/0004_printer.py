"""Fence renderer attempts and authenticate published files."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.add_column("print_jobs", sa.Column("attempt", sa.String()))
    op.add_column("documents", sa.Column("checksum", sa.String()))


def downgrade():
    op.drop_column("documents", "checksum")
    op.drop_column("print_jobs", "attempt")
