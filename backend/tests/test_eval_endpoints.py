import asyncio

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

from app.core.config import Settings, settings
from app.core.database import get_db
from app.main import app, require_operations


def test_eval_endpoints_disabled_by_default(monkeypatch):
    original = settings.enable_eval_endpoints
    settings.enable_eval_endpoints = False

    async def no_op():
        return None

    async def wait_for_shutdown():
        await asyncio.Event().wait()

    monkeypatch.setattr("app.main.recover_stale_work", no_op)
    monkeypatch.setattr("app.main.reminder_scheduler", wait_for_shutdown)
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/eval/conversations",
                json={"awb": "TEST001", "tms_api_key": "tenant-key"},
            )
            assert response.status_code == 404
    finally:
        settings.enable_eval_endpoints = original


def test_eval_endpoint_response_contract(monkeypatch):
    async def no_op():
        return None

    async def wait_for_shutdown():
        await asyncio.Event().wait()

    async def initialize(awb, api_key):
        assert awb == "TEST001"
        assert api_key == "tenant-key"
        return "conversation-1", ["Welcome"]

    async def handle_message(conversation_id, text):
        assert conversation_id == "conversation-1"
        assert text == "Yes"
        return ["Confirmed"]

    monkeypatch.setattr("app.main.recover_stale_work", no_op)
    monkeypatch.setattr("app.main.reminder_scheduler", wait_for_shutdown)
    monkeypatch.setattr(
        "app.main.conversation_service.initialize",
        initialize,
    )
    monkeypatch.setattr(
        "app.main.conversation_service.handle_message",
        handle_message,
    )
    original = settings.enable_eval_endpoints
    settings.enable_eval_endpoints = True
    try:
        with TestClient(app) as client:
            started = client.post(
                "/api/eval/conversations",
                json={"awb": "TEST001", "tms_api_key": "tenant-key"},
            )
            replied = client.post(
                "/api/eval/conversations/conversation-1/messages",
                json={"text": "Yes"},
            )
            blank = client.post(
                "/api/eval/conversations",
                json={"awb": " ", "tms_api_key": "tenant-key"},
            )

        assert started.status_code == 200
        assert started.json() == {
            "conversation_id": "conversation-1",
            "messages": [{"text": "Welcome"}],
        }
        assert replied.status_code == 200
        assert replied.json() == {"messages": [{"text": "Confirmed"}]}
        assert blank.status_code == 422
    finally:
        settings.enable_eval_endpoints = original


def test_operations_routes_reject_missing_tenant_key(monkeypatch):
    async def no_op():
        return None

    async def wait_for_shutdown():
        await asyncio.Event().wait()

    monkeypatch.setattr("app.main.recover_stale_work", no_op)
    monkeypatch.setattr("app.main.reminder_scheduler", wait_for_shutdown)
    original = settings.operations_tenant_keys
    settings.operations_tenant_keys = {"tenant-1": "test-tenant-key"}
    try:
        with TestClient(app) as client:
            response = client.get("/api/operations/shipments")

        assert response.status_code == 401
    finally:
        settings.operations_tenant_keys = original


def test_operations_key_resolves_exactly_one_tenant(monkeypatch):
    original = settings.operations_tenant_keys
    settings.operations_tenant_keys = {
        "tenant-1": "key-one",
        "tenant-2": "key-two",
    }
    try:
        assert require_operations(x_operations_key="key-two") == "tenant-2"
        try:
            require_operations(x_operations_key="not-a-key")
        except HTTPException as exc:
            assert exc.status_code == 401
        else:
            raise AssertionError("Invalid operations key was accepted")
    finally:
        settings.operations_tenant_keys = original


def test_operations_configuration_requires_unique_strong_tenant_keys():
    required_settings = {
        "database_url": "postgresql+asyncpg://user:pass@localhost/db",
        "tms_base_url": "http://localhost",
        "operations_tenant_keys": {
            "a" * 64: "a-weak-key",
        },
        "_env_file": None,
    }
    with pytest.raises(ValidationError):
        Settings(**required_settings)

    required_settings["operations_tenant_keys"] = {
        "a" * 64: "a" * 32,
        "b" * 64: "a" * 32,
    }
    with pytest.raises(ValidationError):
        Settings(**required_settings)


def test_operations_queries_are_tenant_scoped(monkeypatch):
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

        async def scalar(self, statement):
            self.statements.append(statement)

    async def no_op():
        return None

    async def wait_for_shutdown():
        await asyncio.Event().wait()

    database = FakeDatabase()

    async def override_db():
        yield database

    monkeypatch.setattr("app.main.recover_stale_work", no_op)
    monkeypatch.setattr("app.main.reminder_scheduler", wait_for_shutdown)
    monkeypatch.setattr(
        settings,
        "operations_tenant_keys",
        {"tenant-1": "test-tenant-key"},
    )
    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            shipments = client.get(
                "/api/operations/shipments",
                headers={"X-Operations-Key": "test-tenant-key"},
            )
            conversation = client.get(
                "/api/operations/conversations/other-tenant-conversation",
                headers={"X-Operations-Key": "test-tenant-key"},
            )

        assert shipments.status_code == 200
        assert conversation.status_code == 404
        assert len(database.statements) == 3
        for statement in database.statements:
            compiled = statement.compile(dialect=postgresql.dialect())
            assert "shipments.tenant_id" in str(compiled)
            assert "tenant-1" in compiled.params.values()
    finally:
        app.dependency_overrides.pop(get_db, None)
