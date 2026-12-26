"""Add encrypted provisioned TMS credentials scoped to operations tenants.

Revision ID: d8e4f1a6b2c9
Revises: f7a1c9d2e4b6
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d8e4f1a6b2c9"
down_revision: str | Sequence[str] | None = "f7a1c9d2e4b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tenant_tms_credentials",
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("provider_tenant_id", sa.String(length=150), nullable=True),
        sa.Column("encrypted_api_key", sa.Text(), nullable=True),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="provisioning",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id"),
        sa.UniqueConstraint("idempotency_key"),
    )


def downgrade() -> None:
    op.drop_table("tenant_tms_credentials")
