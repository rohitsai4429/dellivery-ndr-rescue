import hashlib
import hmac
import json

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import JSON
from sqlalchemy.types import TypeDecorator

from app.core.config import settings

ENCRYPTED_JSON_PREFIX = "fernet:v1:"


class CredentialConfigurationError(RuntimeError):
    pass


def _encryption_keys() -> list[str]:
    configured = settings.evaluation_credential_encryption_keys
    keys = configured or [settings.evaluation_credential_encryption_key]
    keys = [key for key in keys if key]
    if not keys:
        raise CredentialConfigurationError(
            "Evaluation credential encryption is not configured"
        )
    if len(set(keys)) != len(keys):
        raise CredentialConfigurationError(
            "Evaluation credential encryption keys must be unique"
        )
    return keys


def _fernets() -> list[Fernet]:
    try:
        return [Fernet(key.encode("ascii")) for key in _encryption_keys()]
    except (ValueError, UnicodeEncodeError) as exc:
        raise CredentialConfigurationError(
            "Evaluation credential encryption key configuration is invalid"
        ) from exc


def _fernet() -> Fernet:
    return _fernets()[0]


def encrypt_credential(api_key: str) -> str:
    return _fernet().encrypt(api_key.encode("utf-8")).decode("ascii")


def decrypt_credential(encrypted: str) -> str:
    try:
        token = encrypted.encode("ascii")
        for fernet in _fernets():
            try:
                return fernet.decrypt(token).decode("utf-8")
            except InvalidToken:
                continue
    except (UnicodeEncodeError, UnicodeDecodeError) as exc:
        raise CredentialConfigurationError(
            "Stored evaluation credential cannot be decrypted"
        ) from exc
    raise CredentialConfigurationError(
        "Stored evaluation credential cannot be decrypted"
    )


def encrypt_json(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"))
    token = _fernet().encrypt(payload.encode("utf-8")).decode("ascii")
    return f"{ENCRYPTED_JSON_PREFIX}{token}"


def decrypt_json(value: object) -> object:
    if not isinstance(value, str) or not value.startswith(ENCRYPTED_JSON_PREFIX):
        return value
    token = value.removeprefix(ENCRYPTED_JSON_PREFIX).encode("ascii")
    for fernet in _fernets():
        try:
            return json.loads(fernet.decrypt(token).decode("utf-8"))
        except InvalidToken:
            continue
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CredentialConfigurationError(
                "Stored encrypted JSON cannot be decoded"
            ) from exc
    raise CredentialConfigurationError("Stored encrypted JSON cannot be decrypted")


class EncryptedJSON(TypeDecorator):
    impl = JSON
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return encrypt_json(value)

    def process_result_value(self, value, dialect):
        return decrypt_json(value)


def tenant_fingerprint(api_key: str) -> str:
    configured_key = settings.tenant_fingerprint_key
    if configured_key:
        if len(configured_key) < 32:
            raise CredentialConfigurationError(
                "Tenant fingerprint key must be at least 32 characters"
            )
        try:
            key = configured_key.encode("ascii")
        except UnicodeEncodeError as exc:
            raise CredentialConfigurationError(
                "Tenant fingerprint key must be ASCII"
            ) from exc
    else:
        key = _encryption_keys()[-1].encode("ascii")
    return hmac.new(
        key,
        api_key.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
