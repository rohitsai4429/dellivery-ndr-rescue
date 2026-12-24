"""add customer portal models

Revision ID: c1a2b3d4e5f6
Revises: b2e4c8d1f3a5
Create Date: 2026-12-24
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c1a2b3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "b2e4c8d1f3a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=200), nullable=False),
        sa.Column("password_hash", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("phone_masked", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "email", name="uq_customers_tenant_email"),
    )
    op.create_index("ix_customers_tenant_id", "customers", ["tenant_id"])
    op.create_index("ix_customers_email", "customers", ["email"])
    op.add_column("shipments", sa.Column("customer_id", sa.String(length=36), nullable=True))
    op.create_index("ix_shipments_customer_id", "shipments", ["customer_id"])
    op.create_foreign_key(
        "fk_shipments_customer_id",
        "shipments",
        "customers",
        ["customer_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_shipments_customer_id", "shipments", type_="foreignkey")
    op.drop_index("ix_shipments_customer_id", table_name="shipments")
    op.drop_column("shipments", "customer_id")
    op.drop_index("ix_customers_email", table_name="customers")
    op.drop_index("ix_customers_tenant_id", table_name="customers")
    op.drop_table("customers")
