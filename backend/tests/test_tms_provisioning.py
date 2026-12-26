import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import settings
from app.core.credentials import decrypt_credential
from app.core.database import get_db
from app.core.tenant_credentials import (
    get_provisioned_tms_credential,
    tms_credential_belongs_to_tenant,
)
from app.integrations.tms_contract import SandboxTenantProvisionResponse
from app.main import app, require_operations
from app.models.entities import TenantTMSCredential


class FakeProvisioningDatabase:
    def __init__(self):
        self.records = {}
        self.pending = []

    async def get(self, model, key):
        assert model is TenantTMSCredential
        return self.records.get(key)

    def add(self, record):
        self.pending.append(record)

    async def commit(self):
        for record in self.pending:
            self.records[record.tenant_id] = record
        self.pending.clear()

    async def rollback(self):
        self.pending.clear()


@pytest.mark.asyncio
async def test_provisioned_credential_is_encrypted_and_bound_to_operations_tenant(
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "evaluation_credential_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setattr(settings, "evaluation_credential_encryption_keys", [])
    monkeypatch.setattr(settings, "tms_provider", "dellivery")
    monkeypatch.setattr(settings, "tms_use_mock", False)
    monkeypatch.setattr(
        settings, "dellivery_tms_base_url", "https://tms.example.test"
    )
    monkeypatch.setattr(
        settings,
        "dellivery_tms_provisioning_api_key",
        SecretStr("sandbox-provisioner-test-key"),
    )
    database = FakeProvisioningDatabase()
    provision = AsyncMock(
        side_effect=[
            SandboxTenantProvisionResponse(
                tenant_id="provider-tenant-one",
                api_key=SecretStr("tenant-one-test-key"),
            ),
            SandboxTenantProvisionResponse(
                tenant_id="provider-tenant-two",
                api_key=SecretStr("tenant-two-test-key"),
            ),
        ]
    )
    monkeypatch.setattr(
        "app.main.TMSClient",
        SimpleNamespace(create_sandbox_tenant=provision),
    )

    async def no_op():
        return None

    async def wait_for_shutdown():
        await asyncio.Event().wait()

    monkeypatch.setattr("app.main.recover_stale_work", no_op)
    monkeypatch.setattr("app.main.reminder_scheduler", wait_for_shutdown)

    async def override_db():
        yield database

    app.dependency_overrides[get_db] = override_db
    tenant_id = "operations-tenant-one"
    app.dependency_overrides[require_operations] = lambda: tenant_id
    try:
        with TestClient(app) as client:
            first = client.post(
                "/api/operations/tms/provision",
                json={"name": "Tenant One"},
            )
            repeated = client.post(
                "/api/operations/tms/provision",
                json={"name": "Tenant One"},
            )
            conflicting = client.post(
                "/api/operations/tms/provision",
                json={"name": "Different Tenant Name"},
            )
            tenant_id = "operations-tenant-two"
            second_tenant = client.post(
                "/api/operations/tms/provision",
                json={"name": "Tenant Two"},
            )

        assert first.status_code == 200
        assert first.json() == {
            "status": "provisioned",
            "provider_tenant_id": "provider-tenant-one",
        }
        assert "api_key" not in first.json()
        assert repeated.status_code == 200
        assert repeated.json() == first.json()
        assert conflicting.status_code == 409
        assert second_tenant.status_code == 200
        assert provision.await_count == 2

        record_one = database.records["operations-tenant-one"]
        record_two = database.records["operations-tenant-two"]
        assert record_one.encrypted_api_key != "tenant-one-test-key"
        assert decrypt_credential(record_one.encrypted_api_key) == "tenant-one-test-key"
        assert await get_provisioned_tms_credential(
            database, "operations-tenant-one"
        ) == "tenant-one-test-key"
        assert await tms_credential_belongs_to_tenant(
            database, "operations-tenant-one", "tenant-one-test-key"
        )
        assert not await tms_credential_belongs_to_tenant(
            database, "operations-tenant-two", "tenant-one-test-key"
        )
        assert decrypt_credential(record_two.encrypted_api_key) == "tenant-two-test-key"
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_operations, None)
