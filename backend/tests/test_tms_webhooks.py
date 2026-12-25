import asyncio
import hashlib
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import _persist_webhook_event, app


class FakeWebhookDatabase:
    def __init__(self):
        self.events = {}
        self.pending = []
        self.registration = None
        self.scalar_calls = 0

    async def scalar(self, statement):
        self.scalar_calls += 1
        if self.scalar_calls % 2 == 1 and self.registration is not None:
            parameters = statement.compile().params.values()
            return (
                self.registration
                if self.registration.token_hash in parameters
                else None
            )
        parameters = statement.compile().params.values()
        event_hash = next(
            value
            for value in parameters
            if isinstance(value, str) and len(value) == 64
        )
        return self.events.get(event_hash)

    def add(self, event):
        self.pending.append(event)

    async def commit(self):
        for event in self.pending:
            self.events[event.event_hash] = event
        self.pending.clear()

    async def rollback(self):
        self.pending.clear()


@pytest.mark.asyncio
async def test_webhook_delivery_is_persisted_and_deduplicated():
    database = FakeWebhookDatabase()
    registration = SimpleNamespace(id="hook-1", tenant_id="tenant-1")
    payload = {
        "id": "provider-event-1",
        "event": "ndr.created",
        "data": {"awb": "DLV-TEST-1", "customer_name": "Test Customer"},
    }

    duplicate = await _persist_webhook_event(database, registration, payload)

    assert duplicate is False
    assert len(database.events) == 1
    stored = next(iter(database.events.values()))
    assert stored.tenant_id == "tenant-1"
    assert stored.payload == payload
    assert stored.processing_status == "awaiting_contract_validation"
    assert stored.event_hash == hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()

    assert await _persist_webhook_event(database, registration, payload) is True
    assert len(database.events) == 1

    changed = {**payload, "data": {"awb": "DLV-TEST-2"}}
    assert await _persist_webhook_event(database, registration, changed) is False
    assert len(database.events) == 2


def test_webhook_callback_accepts_and_deduplicates_without_provider_headers(monkeypatch):
    async def no_op():
        return None

    async def wait_for_shutdown():
        await asyncio.Event().wait()

    monkeypatch.setattr("app.main.recover_stale_work", no_op)
    monkeypatch.setattr("app.main.reminder_scheduler", wait_for_shutdown)
    token = "t" * 40
    registration = SimpleNamespace(
        id="hook-2",
        tenant_id="tenant-2",
        token_hash=hashlib.sha256(token.encode("ascii")).hexdigest(),
        status="registered",
    )
    database = FakeWebhookDatabase()
    database.registration = registration

    async def override_db():
        yield database

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            payload = {"opaque-provider-event": {"sensitive": "stored encrypted"}}
            first = client.post(
                f"/api/webhooks/tms/{token}",
                json=payload,
            )
            duplicate = client.post(
                f"/api/webhooks/tms/{token}",
                json=payload,
            )
            unauthorized = client.post(
                "/api/webhooks/tms/unknown-callback-token-unknown-callback",
                json=payload,
            )
        assert first.status_code == 202
        assert first.json() == {"accepted": True, "duplicate": False}
        assert duplicate.status_code == 202
        assert duplicate.json() == {"accepted": True, "duplicate": True}
        assert unauthorized.status_code == 404
        assert len(database.events) == 1
        event = next(iter(database.events.values()))
        assert event.tenant_id == "tenant-2"
        assert event.payload == payload
        assert event.processing_status == "awaiting_contract_validation"
    finally:
        app.dependency_overrides.pop(get_db, None)
