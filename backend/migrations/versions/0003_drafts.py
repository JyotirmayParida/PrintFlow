"""drafts

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-23 22:02:44.970616

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "upload_drafts",
        sa.Column("draft_id", sa.String(), nullable=False),
        sa.Column("ticket_id", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(), nullable=False),
        sa.Column("checksum", sa.String(), nullable=False),
        sa.Column("display_name", sa.String(), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("source_page_count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("quote_id", sa.String(), nullable=True),
        sa.Column("quote_expires_at", sa.DateTime(), nullable=True),
        sa.Column("quote", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(), nullable=True),
        sa.Column("confirmed_job_id", sa.Integer(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("length(storage_key)=32 AND storage_key NOT GLOB '*[^0-9a-f]*'"),
        sa.CheckConstraint("(consumed_at IS NULL) = (confirmed_job_id IS NULL)"),
        sa.CheckConstraint("expires_at>created_at"),
        sa.CheckConstraint("file_size_bytes>0 AND source_page_count BETWEEN 1 AND 20"),
        sa.CheckConstraint("quote_expires_at IS NULL OR quote_expires_at<=expires_at"),
        sa.ForeignKeyConstraint(
            ["confirmed_job_id"],
            ["print_jobs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["customer_tickets.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("confirmed_job_id"),
        sa.UniqueConstraint("draft_id"),
        sa.UniqueConstraint("quote_id"),
        sa.UniqueConstraint("storage_key"),
    )
    with op.batch_alter_table("upload_drafts", schema=None) as batch_op:
        batch_op.create_index(
            "draft_owner", ["ticket_id", "consumed_at", "expires_at"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_upload_drafts_expires_at"), ["expires_at"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("upload_drafts", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_upload_drafts_expires_at"))
        batch_op.drop_index("draft_owner")

    op.drop_table("upload_drafts")
