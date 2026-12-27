import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException

from app.core.config import settings
from app.core.credentials import tenant_fingerprint
from app.main import require_demo


def test_public_demo_is_blocked_when_it_shares_an_operations_tenant(monkeypatch):
    demo_key = "isolated-demo-test-key"
    monkeypatch.setattr(
        settings,
        "evaluation_credential_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setattr(settings, "evaluation_credential_encryption_keys", [])
    monkeypatch.setattr(settings, "tenant_fingerprint_key", "")
    monkeypatch.setattr(settings, "enable_demo_mode", True)
    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "demo_tms_api_key", demo_key)
    monkeypatch.setattr(
        settings,
        "operations_tenant_keys",
        {tenant_fingerprint(demo_key): "operations-test-key"},
    )

    with pytest.raises(HTTPException) as exc_info:
        require_demo()

    assert exc_info.value.status_code == 404


def test_public_demo_is_blocked_when_official_tms_is_selected(monkeypatch):
    monkeypatch.setattr(settings, "enable_demo_mode", True)
    monkeypatch.setattr(settings, "tms_use_mock", False)

    with pytest.raises(HTTPException) as exc_info:
        require_demo()

    assert exc_info.value.status_code == 404


def test_public_demo_remains_available_for_a_separate_demo_admin(monkeypatch):
    demo_key = "isolated-demo-test-key"
    monkeypatch.setattr(
        settings,
        "evaluation_credential_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setattr(settings, "evaluation_credential_encryption_keys", [])
    monkeypatch.setattr(settings, "tenant_fingerprint_key", "fingerprint-key-" * 3)
    monkeypatch.setattr(settings, "enable_demo_mode", True)
    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "demo_tms_api_key", demo_key)
    monkeypatch.setattr(
        settings,
        "operations_tenant_keys",
        {tenant_fingerprint("other-tenant-api-key"): "operations-test-key"},
    )

    require_demo()
