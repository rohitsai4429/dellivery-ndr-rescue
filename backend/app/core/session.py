import base64
import binascii
import hashlib
import hmac
import json
import time

from app.core.config import settings
from app.core.credentials import CredentialConfigurationError

SESSION_COOKIE_NAME = "dellivery_ops_session"
CUSTOMER_SESSION_COOKIE_NAME = "dellivery_customer_session"


def _session_secret() -> bytes:
    secret = settings.session_secret or settings.tenant_fingerprint_key
    if not secret or len(secret) < 16:
        raise CredentialConfigurationError(
            "Session secret or tenant fingerprint key must be configured"
        )
    return hashlib.sha256(f"session:{secret}".encode()).digest()


def create_session_token(
    tenant_id: str,
    role: str = "operator",
    customer_id: str | None = None,
) -> str:
    payload = {
        "tenant_id": tenant_id,
        "role": role,
        "exp": int(time.time()) + settings.session_ttl_hours * 3600,
    }
    if customer_id:
        payload["customer_id"] = customer_id
    raw = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    sig = hmac.new(_session_secret(), raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_session_token(
    token: str | None,
    *,
    demo_admin_tenant_id: str | None = None,
) -> str | None:
    if not token or "." not in token:
        return None
    try:
        raw, sig = token.rsplit(".", 1)
        expected = hmac.new(
            _session_secret(), raw.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        tenant_id = payload.get("tenant_id")
        if not isinstance(tenant_id, str):
            return None
        role = payload.get("role", "operator")
        if role == "operator":
            if tenant_id not in settings.operations_tenant_keys:
                return None
        elif role == "demo_admin":
            if not demo_admin_tenant_id or tenant_id != demo_admin_tenant_id:
                return None
        else:
            return None
        return tenant_id
    except (ValueError, TypeError, binascii.Error, json.JSONDecodeError, CredentialConfigurationError):
        return None


def verify_customer_session_token(token: str | None) -> str | None:
    """Return the customer ID from a signed customer-session token."""
    if not token or "." not in token:
        return None
    try:
        raw, sig = token.rsplit(".", 1)
        expected = hmac.new(_session_secret(), raw.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        if payload.get("role") != "customer":
            return None
        customer_id = payload.get("customer_id")
        return customer_id if isinstance(customer_id, str) and customer_id else None
    except (ValueError, TypeError, binascii.Error, json.JSONDecodeError, CredentialConfigurationError):
        return None
