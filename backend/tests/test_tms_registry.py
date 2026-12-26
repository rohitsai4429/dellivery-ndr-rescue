import pytest

from app.core.config import settings
from app.integrations.tms_registry import validate_tms_startup_config


def test_production_refuses_mock_tms(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "mock")
    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "allow_production_mock_tms", False)
    monkeypatch.setattr(settings, "enable_demo_mode", True)

    with pytest.raises(RuntimeError, match="ALLOW_PRODUCTION_MOCK_TMS"):
        validate_tms_startup_config()


def test_production_allows_mock_only_for_explicit_demo_configuration(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "mock")
    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "tms_mock_in_process", True)
    monkeypatch.setattr(settings, "mock_tms_synthetic_only", True)
    monkeypatch.setattr(settings, "allow_production_mock_tms", True)
    monkeypatch.setattr(settings, "enable_demo_mode", True)

    assert validate_tms_startup_config() == "mock"


def test_production_mock_requires_in_process_mock_configuration(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "mock")
    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "tms_mock_in_process", False)
    monkeypatch.setattr(settings, "mock_tms_synthetic_only", False)
    monkeypatch.setattr(settings, "allow_production_mock_tms", True)
    monkeypatch.setattr(settings, "enable_demo_mode", True)

    with pytest.raises(RuntimeError, match="ALLOW_PRODUCTION_MOCK_TMS"):
        validate_tms_startup_config()


def test_production_in_process_mock_requires_synthetic_only_data(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "mock")
    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "tms_mock_in_process", True)
    monkeypatch.setattr(settings, "mock_tms_synthetic_only", False)
    monkeypatch.setattr(settings, "allow_production_mock_tms", True)
    monkeypatch.setattr(settings, "enable_demo_mode", True)

    with pytest.raises(RuntimeError, match="MOCK_TMS_SYNTHETIC_ONLY"):
        validate_tms_startup_config()


def test_in_process_mock_requires_mock_provider(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "tms_provider", "dellivery")
    monkeypatch.setattr(settings, "tms_use_mock", False)
    monkeypatch.setattr(settings, "tms_mock_in_process", True)

    with pytest.raises(RuntimeError, match="requires TMS_PROVIDER=mock"):
        validate_tms_startup_config()


@pytest.mark.asyncio
async def test_in_process_mock_adapter_uses_synthetic_service_without_network(
    monkeypatch,
):
    from app.integrations.tms_registry import create_tms_adapter

    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "tms_provider", "mock")
    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "tms_mock_in_process", True)
    monkeypatch.setattr(settings, "mock_tms_synthetic_only", True)
    monkeypatch.setattr(settings, "tms_api_key", "in-process-test-key")

    adapter = create_tms_adapter()
    try:
        page = await adapter.list_ndr()
        assert page["items"]
        assert all(item["simulated"] for item in page["items"])
        shipment = await adapter.get_shipment(page["items"][0]["awb"])
        assert shipment["simulated"] is True
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_in_process_mock_adapter_keeps_tenant_data_isolated(monkeypatch):
    from app.integrations.tms_registry import create_tms_adapter

    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "tms_provider", "mock")
    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "tms_mock_in_process", True)
    monkeypatch.setattr(settings, "mock_tms_synthetic_only", True)

    tenant_one = create_tms_adapter(api_key="tenant-one-key")
    tenant_two = create_tms_adapter(api_key="tenant-two-key")
    try:
        shipment = (await tenant_one.list_ndr())["items"][0]
        awb = shipment["awb"]
        await tenant_one.execute_action(
            awb,
            "opt_out",
            {},
            idempotency_key="tenant-one-opt-out",
        )

        assert (await tenant_one.get_shipment(awb))["opted_out"] is True
        assert (await tenant_two.get_shipment(awb))["opted_out"] is False
    finally:
        await tenant_one.close()
        await tenant_two.close()


@pytest.mark.parametrize(
    ("provider", "use_mock", "demo_enabled"),
    [
        ("mock", True, False),
        ("dellivery", False, True),
        ("dellivery", True, True),
    ],
)
def test_production_mock_override_rejects_non_demo_or_conflicting_config(
    monkeypatch, provider, use_mock, demo_enabled
):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", provider)
    monkeypatch.setattr(settings, "tms_use_mock", use_mock)
    monkeypatch.setattr(settings, "tms_mock_in_process", False)
    monkeypatch.setattr(settings, "mock_tms_synthetic_only", False)
    monkeypatch.setattr(settings, "allow_production_mock_tms", True)
    monkeypatch.setattr(settings, "enable_demo_mode", demo_enabled)

    with pytest.raises(RuntimeError, match="only valid"):
        validate_tms_startup_config()


def test_dellivery_requires_an_owner_configured_base_url(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "dellivery")
    monkeypatch.setattr(settings, "tms_use_mock", False)
    monkeypatch.setattr(settings, "tms_mock_in_process", False)
    monkeypatch.setattr(settings, "mock_tms_synthetic_only", False)
    monkeypatch.setattr(settings, "dellivery_tms_base_url", "")

    with pytest.raises(RuntimeError, match="DELLIVERY_TMS_BASE_URL"):
        validate_tms_startup_config()


def test_production_dellivery_requires_https(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "dellivery")
    monkeypatch.setattr(settings, "tms_use_mock", False)
    monkeypatch.setattr(settings, "tms_mock_in_process", False)
    monkeypatch.setattr(settings, "mock_tms_synthetic_only", False)
    monkeypatch.setattr(
        settings, "dellivery_tms_base_url", "http://tms.example.test"
    )

    with pytest.raises(RuntimeError, match="must use HTTPS"):
        validate_tms_startup_config()


def test_valid_configured_production_provider_is_selected(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "dellivery")
    monkeypatch.setattr(settings, "tms_use_mock", False)
    monkeypatch.setattr(settings, "tms_mock_in_process", False)
    monkeypatch.setattr(settings, "mock_tms_synthetic_only", False)
    monkeypatch.setattr(
        settings, "dellivery_tms_base_url", "https://tms.example.test"
    )

    assert validate_tms_startup_config() == "dellivery"
