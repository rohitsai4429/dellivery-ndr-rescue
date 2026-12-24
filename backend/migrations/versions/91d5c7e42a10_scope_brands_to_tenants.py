"""Scope brand configuration to each TMS tenant.

Revision ID: 91d5c7e42a10
Revises: 7c13f1b6a902
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "91d5c7e42a10"
down_revision: Union[str, Sequence[str], None] = "7c13f1b6a902"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "brands",
        sa.Column("tenant_id", sa.String(length=100), nullable=True),
    )
    op.drop_constraint("brands_name_key", "brands", type_="unique")

    op.execute(
        """
        UPDATE brands AS source_brand
        SET tenant_id = (
            SELECT min(shipments.tenant_id)
            FROM shipments
            WHERE shipments.brand_id = source_brand.id
        )
        WHERE EXISTS (
            SELECT 1 FROM shipments WHERE shipments.brand_id = source_brand.id
        )
        """
    )
    op.execute(
        """
        INSERT INTO brands
            (id, tenant_id, name, tone, allowed_actions, supported_languages)
        SELECT
            gen_random_uuid()::text,
            shipments.tenant_id,
            brands.name,
            brands.tone,
            brands.allowed_actions,
            brands.supported_languages
        FROM brands
        JOIN shipments ON shipments.brand_id = brands.id
        WHERE shipments.tenant_id <> brands.tenant_id
        GROUP BY brands.id, shipments.tenant_id
        """
    )
    op.execute(
        """
        UPDATE shipments
        SET brand_id = tenant_brand.id
        FROM brands AS source_brand, brands AS tenant_brand
        WHERE shipments.brand_id = source_brand.id
          AND tenant_brand.name = source_brand.name
          AND tenant_brand.tenant_id = shipments.tenant_id
          AND source_brand.tenant_id <> shipments.tenant_id
        """
    )
    op.execute(
        "UPDATE brands SET tenant_id = 'legacy-unassigned' WHERE tenant_id IS NULL"
    )

    op.alter_column("brands", "tenant_id", nullable=False)
    op.create_unique_constraint(
        "uq_brands_tenant_name",
        "brands",
        ["tenant_id", "name"],
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM brands GROUP BY name HAVING count(*) > 1
            ) THEN
                RAISE EXCEPTION
                    'Cannot restore globally unique brand names without merging tenant settings';
            END IF;
        END
        $$
        """
    )
    op.drop_constraint("uq_brands_tenant_name", "brands", type_="unique")
    op.create_unique_constraint("brands_name_key", "brands", ["name"])
    op.drop_column("brands", "tenant_id")
