"""initial

Revision ID: 0001
Revises:
Create Date: 2026-12-23 21:17:20.445573

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "print_desks",
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("is_active", sa.Boolean(create_constraint=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("print_desks", schema=None) as batch_op:
        batch_op.create_index(
            "one_active_desk", ["is_active"], unique=True, sqlite_where=sa.text("is_active = 1")
        )

    op.create_table(
        "customer_tickets",
        sa.Column("desk_id", sa.Integer(), nullable=False),
        sa.Column("ticket_number", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("expires_at > created_at"),
        sa.CheckConstraint("length(trim(ticket_number)) BETWEEN 1 AND 32"),
        sa.ForeignKeyConstraint(
            ["desk_id"],
            ["print_desks.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticket_number"),
    )
    with op.batch_alter_table("customer_tickets", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_customer_tickets_desk_id"), ["desk_id"], unique=False
        )

    op.create_table(
        "print_jobs",
        sa.Column("ticket_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "QUEUED",
                "PROCESSING",
                "READY",
                "FAILED",
                "CANCELLED",
                "EXPIRED",
                name="job_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("print_mode", sa.String(), nullable=False),
        sa.Column("source_page_count", sa.Integer(), nullable=False),
        sa.Column("selected_page_count", sa.Integer(), nullable=False),
        sa.Column("page_selection", sa.String(), nullable=True),
        sa.Column("copies", sa.Integer(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column("processing_started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("failure_reason", sa.String(), nullable=True),
        sa.Column("worker_pid", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("(status='PROCESSING') = (worker_pid IS NOT NULL)"),
        sa.CheckConstraint("print_mode IN ('mono','colour')"),
        sa.CheckConstraint("typeof(copies)='integer' AND copies BETWEEN 1 AND 5"),
        sa.CheckConstraint("typeof(priority)='integer' AND priority >= 0"),
        sa.CheckConstraint("typeof(retry_count)='integer' AND retry_count BETWEEN 0 AND 3"),
        sa.CheckConstraint(
            "typeof(selected_page_count)='integer' AND "
            "selected_page_count BETWEEN 1 AND source_page_count"
        ),
        sa.CheckConstraint(
            "typeof(source_page_count)='integer' AND source_page_count BETWEEN 1 AND 20"
        ),
        sa.CheckConstraint(
            "worker_pid IS NULL OR (typeof(worker_pid)='integer' AND worker_pid > 0)"
        ),
        sa.CheckConstraint("expires_at > created_at"),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["customer_tickets.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("print_jobs", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_print_jobs_expires_at"), ["expires_at"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_print_jobs_ticket_id"), ["ticket_id"], unique=False
        )
        batch_op.create_index("jobs_queue", ["status", "approved_at"], unique=False)

    op.create_table(
        "documents",
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("document_type", sa.String(), nullable=False),
        sa.Column("storage_key", sa.String(), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("mime_type", sa.String(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("document_type != 'input' OR page_count <= 20"),
        sa.CheckConstraint("document_type IN ('input','output')"),
        sa.CheckConstraint("length(storage_key)=32 AND storage_key NOT GLOB '*[^0-9a-f]*'"),
        sa.CheckConstraint("typeof(file_size_bytes)='integer' AND file_size_bytes >= 0"),
        sa.CheckConstraint("typeof(page_count)='integer' AND page_count BETWEEN 1 AND 100"),
        sa.CheckConstraint("expires_at > created_at"),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["print_jobs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "document_type"),
        sa.UniqueConstraint("storage_key"),
    )
    with op.batch_alter_table("documents", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_documents_expires_at"), ["expires_at"], unique=False
        )

    op.create_table(
        "job_events",
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column(
            "previous_status",
            sa.Enum(
                "PENDING",
                "QUEUED",
                "PROCESSING",
                "READY",
                "FAILED",
                "CANCELLED",
                "EXPIRED",
                name="job_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=True,
        ),
        sa.Column(
            "new_status",
            sa.Enum(
                "PENDING",
                "QUEUED",
                "PROCESSING",
                "READY",
                "FAILED",
                "CANCELLED",
                "EXPIRED",
                name="job_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=True),
        sa.Column("actor_type", sa.String(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["print_jobs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("job_events", schema=None) as batch_op:
        batch_op.create_index("job_history", ["job_id", "id"], unique=False)

    op.create_table(
        "pricing_snapshots",
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("unit_price_paise", sa.Integer(), nullable=False),
        sa.Column("billable_pages", sa.Integer(), nullable=False),
        sa.Column("copies", sa.Integer(), nullable=False),
        sa.Column("total_amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("currency='INR'"),
        sa.CheckConstraint(
            "typeof(billable_pages)='integer' AND billable_pages BETWEEN 1 AND 20"
        ),
        sa.CheckConstraint("typeof(copies)='integer' AND copies BETWEEN 1 AND 5"),
        sa.CheckConstraint(
            "typeof(total_amount_paise)='integer' AND "
            "total_amount_paise = unit_price_paise * billable_pages * copies"
        ),
        sa.CheckConstraint("typeof(unit_price_paise)='integer' AND unit_price_paise >= 0"),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["print_jobs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id"),
    )

    op.execute("""
        INSERT INTO print_desks (name,is_active,created_at,updated_at)
        VALUES ('PrintFlow',1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)
    """)
    for table in ("job_events", "pricing_snapshots"):
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""
                CREATE TRIGGER immutable_{table}_{action} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT, 'immutable record'); END
            """)
    op.execute("""
        CREATE TRIGGER require_price BEFORE UPDATE OF status ON print_jobs
        WHEN NEW.status = 'QUEUED' AND NOT EXISTS (
          SELECT 1 FROM pricing_snapshots WHERE job_id=NEW.id
          AND copies=NEW.copies AND billable_pages=NEW.selected_page_count
        )
        BEGIN SELECT RAISE(ABORT, 'missing or inconsistent snapshot'); END
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP TRIGGER require_price")
    op.drop_table("pricing_snapshots")
    with op.batch_alter_table("job_events", schema=None) as batch_op:
        batch_op.drop_index("job_history")

    op.drop_table("job_events")
    with op.batch_alter_table("documents", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_documents_expires_at"))

    op.drop_table("documents")
    with op.batch_alter_table("print_jobs", schema=None) as batch_op:
        batch_op.drop_index("jobs_queue")
        batch_op.drop_index(batch_op.f("ix_print_jobs_ticket_id"))
        batch_op.drop_index(batch_op.f("ix_print_jobs_expires_at"))

    op.drop_table("print_jobs")
    with op.batch_alter_table("customer_tickets", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_customer_tickets_desk_id"))

    op.drop_table("customer_tickets")
    with op.batch_alter_table("print_desks", schema=None) as batch_op:
        batch_op.drop_index("one_active_desk", sqlite_where=sa.text("is_active = 1"))

    op.drop_table("print_desks")
