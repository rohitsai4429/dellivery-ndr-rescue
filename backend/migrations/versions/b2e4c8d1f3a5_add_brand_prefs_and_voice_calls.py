"""Add brand reminder preferences and voice call escalation records.

Revision ID: b2e4c8d1f3a5
Revises: 3ab72ed0c614
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b2e4c8d1f3a5"
down_revision: str | Sequence[str] | None = "3ab72ed0c614"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "brands",
        sa.Column(
            "reminder_interval_minutes",
            sa.Integer(),
            nullable=False,
            server_default="30",
        ),
    )
    op.add_column(
        "brands",
        sa.Column(
            "messaging_preferences",
            sa.JSON(),
            nullable=False,
            server_default="{}",
        ),
    )
    op.create_table(
        "voice_calls",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("shipment_id", sa.String(length=36), nullable=False),
        sa.Column("call_number", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("simulated", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("outcome", sa.String(length=50), nullable=True),
        sa.Column("transcript_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
        sa.ForeignKeyConstraint(["shipment_id"], ["shipments.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "conversation_id",
            "call_number",
            name="uq_voice_call_attempt",
        ),
    )
    op.create_index(
        "ix_voice_calls_conversation_id", "voice_calls", ["conversation_id"]
    )
    op.create_index("ix_voice_calls_shipment_id", "voice_calls", ["shipment_id"])


def downgrade() -> None:
    op.drop_index("ix_voice_calls_shipment_id", table_name="voice_calls")
    op.drop_index("ix_voice_calls_conversation_id", table_name="voice_calls")
    op.drop_table("voice_calls")
    op.drop_column("brands", "messaging_preferences")
    op.drop_column("brands", "reminder_interval_minutes")
