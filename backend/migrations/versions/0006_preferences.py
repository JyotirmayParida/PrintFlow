"""Single desk rates. Import local installation values on first migrated startup."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.create_table(
        "business_preferences",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("mono_paise", sa.Integer),
        sa.Column("colour_paise", sa.Integer),
        sa.Column("mono_ms", sa.Integer),
        sa.Column("colour_ms", sa.Integer),
        sa.Column("setup_ms", sa.Integer),
        sa.Column("aging_ms", sa.Integer),
        sa.CheckConstraint(
            "id = 1 AND (revision = 0 OR (revision > 0 AND "
            "(mono_paise IS NOT NULL AND "
            "typeof(mono_paise)='integer' AND mono_paise BETWEEN 0 AND 10000000) AND "
            "(colour_paise IS NOT NULL AND "
            "typeof(colour_paise)='integer' AND colour_paise BETWEEN 0 AND 10000000) AND "
            "(mono_ms IS NOT NULL AND "
            "typeof(mono_ms)='integer' AND mono_ms BETWEEN 1 AND 86400000) AND "
            "(colour_ms IS NOT NULL AND "
            "typeof(colour_ms)='integer' AND colour_ms BETWEEN 1 AND 86400000) AND "
            "(setup_ms IS NOT NULL AND "
            "typeof(setup_ms)='integer' AND setup_ms BETWEEN 0 AND 86400000) AND "
            "(aging_ms IS NOT NULL AND "
            "typeof(aging_ms)='integer' AND aging_ms BETWEEN 1 AND 86400000)))"
        ),
    )


def downgrade():
    op.drop_table("business_preferences")
