import pytest
from cryptography.fernet import Fernet

from app.core.config import settings
from app.core.credentials import (
    CredentialConfigurationError,
    EncryptedJSON,
    decrypt_credential,
    decrypt_json,
    encrypt_credential,
    encrypt_json,
    tenant_fingerprint,
)


def test_evaluation_credentials_are_encrypted_and_tenant_scoped(monkeypatch):
    monkeypatch.setattr(
        settings,
        "evaluation_credential_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )
    encrypted = encrypt_credential("tenant-secret")

    assert encrypted != "tenant-secret"
    assert decrypt_credential(encrypted) == "tenant-secret"
    assert tenant_fingerprint("tenant-secret") == tenant_fingerprint("tenant-secret")
    assert tenant_fingerprint("tenant-secret") != tenant_fingerprint("other-secret")


def test_missing_encryption_key_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "evaluation_credential_encryption_key", "")
    monkeypatch.setattr(settings, "evaluation_credential_encryption_keys", [])
    monkeypatch.setattr(settings, "tenant_fingerprint_key", "")

    with pytest.raises(CredentialConfigurationError):
        encrypt_credential("tenant-secret")

    with pytest.raises(CredentialConfigurationError):
        tenant_fingerprint("tenant-secret")


def test_keyring_supports_rotation_without_changing_tenant_identity(monkeypatch):
    old_key = Fernet.generate_key().decode("ascii")
    new_key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "evaluation_credential_encryption_key", old_key)
    monkeypatch.setattr(settings, "evaluation_credential_encryption_keys", [])
    monkeypatch.setattr(settings, "tenant_fingerprint_key", "")
    old_credential = encrypt_credential("tenant-secret")
    old_fingerprint = tenant_fingerprint("tenant-secret")

    monkeypatch.setattr(settings, "evaluation_credential_encryption_key", new_key)
    monkeypatch.setattr(
        settings,
        "evaluation_credential_encryption_keys",
        [new_key, old_key],
    )
    assert decrypt_credential(old_credential) == "tenant-secret"
    assert tenant_fingerprint("tenant-secret") == old_fingerprint

    new_credential = encrypt_credential("next-secret")
    assert decrypt_credential(new_credential) == "next-secret"
    monkeypatch.setattr(
        settings,
        "tenant_fingerprint_key",
        old_key,
    )
    monkeypatch.setattr(
        settings,
        "evaluation_credential_encryption_keys",
        [new_key],
    )
    assert tenant_fingerprint("tenant-secret") == old_fingerprint


def test_sensitive_json_is_encrypted_and_round_trips(monkeypatch):
    monkeypatch.setattr(
        settings,
        "evaluation_credential_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )
    value = {"pending_payload": {"line1": "42 Example Street", "pincode": "560001"}}
    encrypted = EncryptedJSON().process_bind_param(value, None)

    assert isinstance(encrypted, str)
    assert "Example Street" not in encrypted
    assert "560001" not in encrypted
    assert EncryptedJSON().process_result_value(encrypted, None) == value
    assert decrypt_json(encrypted) == value


def test_sensitive_json_supports_decryption_with_old_key(monkeypatch):
    old_key = Fernet.generate_key().decode("ascii")
    new_key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "evaluation_credential_encryption_key", old_key)
    monkeypatch.setattr(settings, "evaluation_credential_encryption_keys", [])
    encrypted = encrypt_json({"address": "42 Example Street"})
    monkeypatch.setattr(settings, "evaluation_credential_encryption_key", new_key)
    monkeypatch.setattr(
        settings,
        "evaluation_credential_encryption_keys",
        [new_key, old_key],
    )

    assert decrypt_json(encrypted) == {"address": "42 Example Street"}
