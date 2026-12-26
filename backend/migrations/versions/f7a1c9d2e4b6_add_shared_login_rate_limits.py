"""store login failures in PostgreSQL for cross-process rate limiting

Revision ID: f7a1c9d2e4b6
Revises: e1f2a3b4c5d6
Create Date: 2026-12-26
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f7a1c9d2e4b6"
down_revision: str | Sequence[str] | None = "e1f2a3b4c5d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "login_rate_limit_attempts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "attempted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_login_rate_limit_attempts_key_time",
        "login_rate_limit_attempts",
        ["key_hash", "attempted_at"],
    )
    op.create_index(
        "ix_login_rate_limit_attempts_time",
        "login_rate_limit_attempts",
        ["attempted_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_login_rate_limit_attempts_time",
        table_name="login_rate_limit_attempts",
    )
    op.drop_index(
        "ix_login_rate_limit_attempts_key_time",
        table_name="login_rate_limit_attempts",
    )
    op.drop_table("login_rate_limit_attempts")
