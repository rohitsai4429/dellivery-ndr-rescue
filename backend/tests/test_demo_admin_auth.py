import asyncio

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy.dialects import postgresql

from app.core.config import Settings, settings
from app.core.credentials import tenant_fingerprint
from app.core.database import get_db
from app.core.session import SESSION_COOKIE_NAME, create_session_token
from app.main import app

DEMO_TMS_KEY = "synthetic-demo-tenant-key"
DEMO_ADMIN_KEY = "demo-admin-secret-" * 3
OTHER_TENANT_KEY = "non-demo-tenant-operations-key"
OTHER_OPERATIONS_KEY = "operations-secret-" * 3


class FakeResult:
    def scalar_one(self):
        return 0

    def scalars(self):
        return self

    def all(self):
        return []


class FakeDatabase:
    def __init__(self):
        self.statements = []

    async def execute(self, statement):
        self.statements.append(statement)
        return FakeResult()

    async def commit(self):
        return None

    async def rollback(self):
        return None


@pytest.fixture
def configured_demo_auth(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "enable_demo_mode", True)
    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "tms_provider", "mock")
    monkeypatch.setattr(settings, "tms_mock_in_process", True)
    monkeypatch.setattr(settings, "mock_tms_synthetic_only", True)
    monkeypatch.setattr(settings, "allow_production_mock_tms", False)
    monkeypatch.setattr(settings, "enable_startup_recovery", False)
    monkeypatch.setattr(settings, "enable_reminder_scheduler", False)
    monkeypatch.setattr(settings, "session_cookie_secure", True)
    monkeypatch.setattr(settings, "session_secret", "session-secret-for-tests-" * 2)
    monkeypatch.setattr(settings, "tenant_fingerprint_key", "fingerprint-key-for-tests-" * 2)
    monkeypatch.setattr(settings, "demo_tms_api_key", DEMO_TMS_KEY)
    monkeypatch.setattr(settings, "demo_admin_key", SecretStr(DEMO_ADMIN_KEY))
    demo_tenant_id = tenant_fingerprint(DEMO_TMS_KEY)
    other_tenant_id = tenant_fingerprint(OTHER_TENANT_KEY)
    monkeypatch.setattr(
        settings,
        "operations_tenant_keys",
        {other_tenant_id: OTHER_OPERATIONS_KEY},
    )

    database = FakeDatabase()

    async def override_db():
        yield database

    async def allow_login(_db, _rate_key):
        return True, 0

    async def ignore_attempt(_db, _rate_key):
        return None

    async def no_op():
        return None

    async def wait_for_shutdown():
        await asyncio.Event().wait()

    monkeypatch.setattr("app.main.recover_stale_work", no_op)
    monkeypatch.setattr("app.main.reminder_scheduler", wait_for_shutdown)
    monkeypatch.setattr("app.main.login_rate_limiter.check", allow_login)
    monkeypatch.setattr("app.main.login_rate_limiter.record_failure", ignore_attempt)
    monkeypatch.setattr("app.main.login_rate_limiter.clear", ignore_attempt)
    app.dependency_overrides[get_db] = override_db
    try:
        yield demo_tenant_id, other_tenant_id, database
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_demo_admin_login_and_protected_route_are_demo_tenant_scoped(
    configured_demo_auth,
):
    demo_tenant_id, _, database = configured_demo_auth
    with TestClient(app, base_url="https://testserver") as client:
        response = client.post("/api/auth/login", json={"api_key": DEMO_ADMIN_KEY})
        assert response.status_code == 200
        assert response.json() == {
            "authenticated": True,
            "tenant_id_prefix": demo_tenant_id[:12],
        }
        assert DEMO_ADMIN_KEY not in response.text
        set_cookie = response.headers["set-cookie"].lower()
        assert "httponly" in set_cookie
        assert "samesite=lax" in set_cookie
        assert "secure" in set_cookie
        assert client.cookies.get(SESSION_COOKIE_NAME)

        protected = client.get("/api/operations/shipments")
        assert protected.status_code == 200
        me = client.get("/api/auth/me")
        assert me.status_code == 200
        assert me.json()["tenant_id_prefix"] == demo_tenant_id[:12]

        client.cookies.clear()
        unauthenticated = client.get("/api/operations/shipments")
        assert unauthenticated.status_code == 401

    assert all(
        "shipments.tenant_id" in str(statement.compile(dialect=postgresql.dialect()))
        and demo_tenant_id in statement.compile(dialect=postgresql.dialect()).params.values()
        for statement in database.statements
    )


def test_demo_admin_rejects_invalid_credentials(configured_demo_auth):
    with TestClient(app, base_url="https://testserver") as client:
        response = client.post(
            "/api/auth/login",
            json={"api_key": "invalid-demo-admin-key"},
        )
        oversized_key = "x" * 513
        invalid_request = client.post(
            "/api/auth/login",
            json={"api_key": oversized_key},
        )

    assert response.status_code == 401
    assert DEMO_ADMIN_KEY not in response.text
    assert SESSION_COOKIE_NAME not in response.cookies
    assert invalid_request.status_code == 422
    assert oversized_key not in invalid_request.text


def test_demo_admin_login_is_disabled_outside_demo_mode(
    configured_demo_auth,
    monkeypatch,
):
    monkeypatch.setattr(settings, "enable_demo_mode", False)
    with TestClient(app, base_url="https://testserver") as client:
        response = client.post("/api/auth/login", json={"api_key": DEMO_ADMIN_KEY})

    assert response.status_code == 401
    assert SESSION_COOKIE_NAME not in response.cookies


def test_demo_admin_session_cannot_claim_another_tenant(
    configured_demo_auth,
):
    _, other_tenant_id, _ = configured_demo_auth
    forged_scope = create_session_token(other_tenant_id, role="demo_admin")
    with TestClient(app, base_url="https://testserver") as client:
        client.cookies.set(SESSION_COOKIE_NAME, forged_scope)
        response = client.get("/api/operations/shipments")

    assert response.status_code == 401


def test_demo_fingerprint_cannot_be_authenticated_through_operations_key(
    configured_demo_auth,
    monkeypatch,
):
    demo_tenant_id, _, _ = configured_demo_auth
    monkeypatch.setattr(
        settings,
        "operations_tenant_keys",
        {demo_tenant_id: OTHER_OPERATIONS_KEY},
    )
    with TestClient(app, base_url="https://testserver") as client:
        response = client.post(
            "/api/auth/login",
            json={"api_key": OTHER_OPERATIONS_KEY},
        )

    assert response.status_code == 401


def test_demo_admin_session_is_rejected_if_provider_switches_to_live_tms(
    configured_demo_auth,
    monkeypatch,
):
    with TestClient(app, base_url="https://testserver") as client:
        login = client.post("/api/auth/login", json={"api_key": DEMO_ADMIN_KEY})
        assert login.status_code == 200
        monkeypatch.setattr(settings, "tms_provider", "dellivery")
        protected = client.get("/api/operations/shipments")

    assert protected.status_code == 401


def test_regular_operations_login_remains_scoped_to_configured_tenant(
    configured_demo_auth,
):
    _, other_tenant_id, database = configured_demo_auth
    with TestClient(app, base_url="https://testserver") as client:
        response = client.post(
            "/api/auth/login",
            json={"api_key": OTHER_OPERATIONS_KEY},
        )
        assert response.status_code == 200
        protected = client.get("/api/operations/shipments")

    assert protected.status_code == 200
    assert all(
        other_tenant_id in statement.compile(dialect=postgresql.dialect()).params.values()
        for statement in database.statements
    )


def test_demo_admin_key_must_be_strong_and_distinct_from_tenant_credentials():
    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql+asyncpg://user:pass@localhost/db",
            demo_admin_key="short",
            _env_file=None,
        )

    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql+asyncpg://user:pass@localhost/db",
            demo_admin_key=DEMO_ADMIN_KEY,
            demo_tms_api_key=DEMO_ADMIN_KEY,
            _env_file=None,
        )
