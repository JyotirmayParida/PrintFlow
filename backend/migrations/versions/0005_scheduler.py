"""Single desk scheduling preferences. Queue entry comes from lifecycle events."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.create_table(
        "scheduler",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("policy", sa.String, nullable=False),
        sa.Column("automatic", sa.Boolean(create_constraint=True), nullable=False),
        sa.CheckConstraint("id=1"),
        sa.CheckConstraint("policy IN ('FCFS','SJF','PRIORITY','AGING')"),
    )
    op.execute("INSERT INTO scheduler (id,policy,automatic) VALUES (1,'FCFS',0)")
    # Earlier releases had no operator priority control. Zero was the default.
    op.execute(
        "UPDATE print_jobs SET priority=1 WHERE priority=0 "
        "AND status IN ('PENDING','QUEUED','FAILED')"
    )


def downgrade():
    op.drop_table("scheduler")
