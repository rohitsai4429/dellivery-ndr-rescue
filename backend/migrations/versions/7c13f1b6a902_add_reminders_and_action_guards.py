"""Add persistent reminder records and action concurrency safeguards.

Revision ID: 7c13f1b6a902
Revises: 5dfae9bbc345
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "7c13f1b6a902"
down_revision: Union[str, Sequence[str], None] = "5dfae9bbc345"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("encrypted_tms_credential", sa.Text(), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "tms_actions",
        sa.Column("shipment_id", sa.String(length=36), nullable=True),
    )
    op.add_column(
        "tms_actions",
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        UPDATE tms_actions AS actions
        SET shipment_id = conversations.shipment_id
        FROM conversations
        WHERE actions.conversation_id = conversations.id
        """
    )
    op.execute("UPDATE tms_actions SET updated_at = created_at WHERE updated_at IS NULL")
    op.alter_column("tms_actions", "shipment_id", nullable=False)
    op.alter_column("tms_actions", "updated_at", nullable=False)
    op.create_foreign_key(
        "fk_tms_actions_shipment_id",
        "tms_actions",
        "shipments",
        ["shipment_id"],
        ["id"],
    )
    op.create_index(
        "ix_tms_actions_shipment_id", "tms_actions", ["shipment_id"]
    )
    op.create_index(
        "uq_tms_actions_active_shipment",
        "tms_actions",
        ["shipment_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('pending', 'executing', 'uncertain')"
        ),
    )
    op.create_table(
        "reminders",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("reminder_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "conversation_id",
            "reminder_number",
            name="uq_reminder_attempt",
        ),
    )
    op.create_index(
        "ix_reminders_conversation_id", "reminders", ["conversation_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_reminders_conversation_id", table_name="reminders")
    op.drop_table("reminders")
    op.drop_index("uq_tms_actions_active_shipment", table_name="tms_actions")
    op.drop_index("ix_tms_actions_shipment_id", table_name="tms_actions")
    op.drop_constraint(
        "fk_tms_actions_shipment_id", "tms_actions", type_="foreignkey"
    )
    op.drop_column("tms_actions", "updated_at")
    op.drop_column("tms_actions", "shipment_id")
    op.drop_column("conversations", "processing_started_at")
    op.drop_column("conversations", "encrypted_tms_credential")
