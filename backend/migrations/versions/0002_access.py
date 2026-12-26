"""access

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-23 21:34:23.128467

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "desk_qrs",
        sa.Column("desk_id", sa.Integer(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("expires_at>created_at"),
        sa.CheckConstraint("length(digest)=64"),
        sa.ForeignKeyConstraint(
            ["desk_id"],
            ["print_desks.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("digest"),
    )
    with op.batch_alter_table("desk_qrs", schema=None) as batch_op:
        batch_op.create_index(
            "current_qr", ["desk_id"], unique=True, sqlite_where=sa.text("revoked_at IS NULL")
        )
        batch_op.create_index(
            batch_op.f("ix_desk_qrs_expires_at"), ["expires_at"], unique=False
        )

    op.create_table(
        "operators",
        sa.Column("desk_id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("is_active", sa.Boolean(create_constraint=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("id=1"),
        sa.ForeignKeyConstraint(
            ["desk_id"],
            ["print_desks.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "customer_sessions",
        sa.Column("ticket_id", sa.Integer(), nullable=False),
        sa.Column("join_digest", sa.String(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("expires_at>created_at"),
        sa.CheckConstraint("length(digest)=64"),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["customer_tickets.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("digest"),
        sa.UniqueConstraint("join_digest"),
        sa.UniqueConstraint("ticket_id"),
    )
    with op.batch_alter_table("customer_sessions", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_customer_sessions_expires_at"), ["expires_at"], unique=False
        )

    op.create_table(
        "operator_sessions",
        sa.Column("operator_id", sa.Integer(), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("expires_at>created_at"),
        sa.CheckConstraint("length(digest)=64"),
        sa.ForeignKeyConstraint(
            ["operator_id"],
            ["operators.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("digest"),
    )
    with op.batch_alter_table("operator_sessions", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_operator_sessions_expires_at"), ["expires_at"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_operator_sessions_operator_id"), ["operator_id"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("operator_sessions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_operator_sessions_operator_id"))
        batch_op.drop_index(batch_op.f("ix_operator_sessions_expires_at"))

    op.drop_table("operator_sessions")
    with op.batch_alter_table("customer_sessions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_customer_sessions_expires_at"))

    op.drop_table("customer_sessions")
    op.drop_table("operators")
    with op.batch_alter_table("desk_qrs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_desk_qrs_expires_at"))
        batch_op.drop_index("current_qr", sqlite_where=sa.text("revoked_at IS NULL"))

    op.drop_table("desk_qrs")
