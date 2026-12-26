import asyncio
import hashlib
import json
import uuid
from types import SimpleNamespace

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.credentials import encrypt_credential
from app.core.database import get_db
from app.main import _persist_webhook_event, app
from app.models.entities import (
    Brand,
    Shipment,
    TenantTMSCredential,
    TMSWebhookEvent,
)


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


class FakeNDRWebhookDatabase:
    def __init__(self, registration, credential):
        self.registration = registration
        self.credentials = {registration.tenant_id: credential}
        self.events = {}
        self.shipments = {}
        self.pending = []

    async def scalar(self, statement):
        sql = str(statement)
        params = statement.compile().params.values()
        if "tms_webhook_registrations" in sql:
            return self.registration
        if "tms_webhook_events" in sql:
            event_hash = next(
                value for value in params if isinstance(value, str) and len(value) == 64
            )
            return self.events.get(event_hash)
        if "shipments" in sql:
            awb = next(
                value
                for value in params
                if isinstance(value, str) and value.startswith("DLV-")
            )
            return self.shipments.get((self.registration.tenant_id, awb))
        if "brands" in sql or "conversations" in sql:
            return None
        raise AssertionError(f"Unexpected query: {sql}")

    async def get(self, model, key):
        assert model is TenantTMSCredential
        return self.credentials.get(key)

    def add(self, entity):
        self.pending.append(entity)

    async def flush(self):
        for entity in self.pending:
            if isinstance(entity, (Brand, Shipment)) and entity.id is None:
                entity.id = str(uuid.uuid4())

    async def commit(self):
        for entity in self.pending:
            if isinstance(entity, TMSWebhookEvent):
                self.events[entity.event_hash] = entity
            elif isinstance(entity, Shipment):
                self.shipments[(entity.tenant_id, entity.awb)] = entity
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
    assert stored.processing_status == "pending"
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


def test_ndr_created_webhook_is_durable_and_retried_without_cross_tenant_access(
    monkeypatch,
):
    async def no_op():
        return None

    async def wait_for_shutdown():
        await asyncio.Event().wait()

    monkeypatch.setattr(
        settings,
        "evaluation_credential_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setattr(settings, "evaluation_credential_encryption_keys", [])
    monkeypatch.setattr(settings, "tenant_fingerprint_key", "")
    monkeypatch.setattr("app.main.recover_stale_work", no_op)
    monkeypatch.setattr("app.main.reminder_scheduler", wait_for_shutdown)

    token = "w" * 40
    registration = SimpleNamespace(
        id="ndr-hook",
        tenant_id="operations-tenant-one",
        token_hash=hashlib.sha256(token.encode("ascii")).hexdigest(),
        status="registered",
    )
    credential = TenantTMSCredential(
        tenant_id=registration.tenant_id,
        encrypted_api_key=encrypt_credential("tenant-one-test-key"),
        request_hash="a" * 64,
        idempotency_key="b" * 64,
        status="provisioned",
    )
    database = FakeNDRWebhookDatabase(registration, credential)
    calls = []

    class FakeTMSClient:
        def __init__(self, api_key):
            assert api_key == "tenant-one-test-key"

        async def get_shipment(self, awb):
            calls.append(awb)
            if len(calls) == 1:
                raise httpx.ConnectError("TMS temporarily unavailable")
            return {"awb": awb, "status": "open", "reason_code": "ADDRESS_ISSUE"}

        async def close(self):
            return None

    monkeypatch.setattr("app.main.TMSClient", FakeTMSClient)

    async def override_db():
        yield database

    app.dependency_overrides[get_db] = override_db
    payload = {
        "id": "official-event-1",
        "event": "ndr.created",
        "data": {
            "awb": "DLV-WEBHOOK-1",
            "reason_code": "ADDRESS_ISSUE",
            "language": "en",
        },
    }
    try:
        with TestClient(app) as client:
            retryable = client.post(f"/api/webhooks/tms/{token}", json=payload)
            processed = client.post(f"/api/webhooks/tms/{token}", json=payload)
            invalid = client.post(
                f"/api/webhooks/tms/{token}",
                json={"event": "ndr.created", "data": {"awb": " "}},
            )

        assert retryable.status_code == 503
        assert processed.status_code == 202
        assert processed.json() == {
            "accepted": True,
            "duplicate": True,
            "processing_status": "processed",
        }
        assert invalid.status_code == 400
        assert len(database.events) == 1
        assert len(database.shipments) == 1
        shipment = next(iter(database.shipments.values()))
        assert shipment.tenant_id == "operations-tenant-one"
        assert shipment.awb == "DLV-WEBHOOK-1"
        assert shipment.ndr_reason == "ADDRESS_ISSUE"
        assert calls == ["DLV-WEBHOOK-1", "DLV-WEBHOOK-1"]
    finally:
        app.dependency_overrides.pop(get_db, None)
