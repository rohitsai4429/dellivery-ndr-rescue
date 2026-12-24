"""Encrypt persisted conversation state and action payloads.

Revision ID: 3ab72ed0c614
Revises: 91d5c7e42a10
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

from app.core.credentials import (
    decrypt_credential,
    decrypt_json,
    encrypt_credential,
    encrypt_json,
)

revision: str = "3ab72ed0c614"
down_revision: str | Sequence[str] | None = "91d5c7e42a10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _convert_table(table: str, column: str) -> None:
    connection = op.get_bind()
    last_id = ""
    while True:
        rows = connection.execute(
            sa.text(
                f"SELECT id, {column} FROM {table} "
                "WHERE id > :last_id ORDER BY id LIMIT 500"
            ),
            {"last_id": last_id},
        ).fetchall()
        if not rows:
            break
        for row in rows:
            last_id = row[0]
            value = row[1]
            if value is None:
                continue
            encrypted = encrypt_json(decrypt_json(value))
            connection.execute(
                sa.text(
                    f"UPDATE {table} SET {column} = CAST(:value AS json) "
                    "WHERE id = :id"
                ),
                {"id": row[0], "value": json.dumps(encrypted)},
            )


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute("-- Sensitive JSON encryption backfill requires a live database")
        return
    _convert_table("conversations", "state")
    _convert_table("tms_actions", "payload")
    _convert_table("tms_actions", "response")

    connection = op.get_bind()
    last_id = ""
    while True:
        credentials = connection.execute(
            sa.text(
                "SELECT id, encrypted_tms_credential FROM conversations "
                "WHERE id > :last_id AND encrypted_tms_credential IS NOT NULL "
                "ORDER BY id LIMIT 500"
            ),
            {"last_id": last_id},
        ).fetchall()
        if not credentials:
            break
        for conversation_id, encrypted in credentials:
            last_id = conversation_id
            credential = decrypt_credential(encrypted)
            connection.execute(
                sa.text(
                    "UPDATE conversations SET encrypted_tms_credential = :value "
                    "WHERE id = :id"
                ),
                {
                    "id": conversation_id,
                    "value": encrypt_credential(credential),
                },
            )


def downgrade() -> None:
    if context.is_offline_mode():
        op.execute("-- Sensitive JSON decryption backfill requires a live database")
        return
    connection = op.get_bind()
    for table, column in (
        ("conversations", "state"),
        ("tms_actions", "payload"),
        ("tms_actions", "response"),
    ):
        last_id = ""
        while True:
            rows = connection.execute(
                sa.text(
                    f"SELECT id, {column} FROM {table} "
                    "WHERE id > :last_id ORDER BY id LIMIT 500"
                ),
                {"last_id": last_id},
            ).fetchall()
            if not rows:
                break
            for row in rows:
                last_id = row[0]
                decrypted = decrypt_json(row[1])
                connection.execute(
                    sa.text(
                        f"UPDATE {table} SET {column} = CAST(:value AS json) "
                        "WHERE id = :id"
                    ),
                    {"id": row[0], "value": json.dumps(decrypted)},
                )
