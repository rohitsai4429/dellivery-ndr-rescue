"""merge customer portal and webhook migration heads

Revision ID: f4a5b6c7d8e9
Revises: 4d7e9a1c6b30, c1a2b3d4e5f6
Create Date: 2026-12-24
"""
from typing import Sequence, Union


revision: str = "f4a5b6c7d8e9"
down_revision: Union[str, Sequence[str], None] = (
    "4d7e9a1c6b30",
    "c1a2b3d4e5f6",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
