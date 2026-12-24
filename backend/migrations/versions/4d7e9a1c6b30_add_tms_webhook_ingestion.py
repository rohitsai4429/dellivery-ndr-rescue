"""Add tenant-scoped TMS webhook registrations and deduplicated events.

Revision ID: 4d7e9a1c6b30
Revises: b2e4c8d1f3a5
"""

from typing import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4d7e9a1c6b30"
down_revision: str | Sequence[str] | None = "b2e4c8d1f3a5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tms_webhook_registrations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("encrypted_token", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="registering",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            name="uq_tms_webhook_registrations_tenant",
        ),
        sa.UniqueConstraint(
            "token_hash",
            name="uq_tms_webhook_registrations_token",
        ),
    )
    op.create_index(
        "ix_tms_webhook_registrations_tenant_id",
        "tms_webhook_registrations",
        ["tenant_id"],
    )
    op.create_table(
        "tms_webhook_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("webhook_id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("event_hash", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "processing_status",
            sa.String(length=40),
            nullable=False,
            server_default="awaiting_contract_validation",
        ),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["webhook_id"],
            ["tms_webhook_registrations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "webhook_id",
            "event_hash",
            name="uq_tms_webhook_event_delivery",
        ),
    )
    op.create_index(
        "ix_tms_webhook_events_webhook_id",
        "tms_webhook_events",
        ["webhook_id"],
    )
    op.create_index(
        "ix_tms_webhook_events_tenant_id",
        "tms_webhook_events",
        ["tenant_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_tms_webhook_events_tenant_id", table_name="tms_webhook_events")
    op.drop_index("ix_tms_webhook_events_webhook_id", table_name="tms_webhook_events")
    op.drop_table("tms_webhook_events")
    op.drop_index(
        "ix_tms_webhook_registrations_tenant_id",
        table_name="tms_webhook_registrations",
    )
    op.drop_table("tms_webhook_registrations")
