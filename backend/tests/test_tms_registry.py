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
    monkeypatch.setattr(settings, "allow_production_mock_tms", True)
    monkeypatch.setattr(settings, "enable_demo_mode", True)
    monkeypatch.setattr(settings, "tms_mock_url", "mock-tms.internal:10000")

    assert validate_tms_startup_config() == "mock"


def test_production_mock_requires_a_non_loopback_mock_service(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "mock")
    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "allow_production_mock_tms", True)
    monkeypatch.setattr(settings, "enable_demo_mode", True)
    monkeypatch.setattr(settings, "tms_mock_url", "http://127.0.0.1:8001")

    with pytest.raises(RuntimeError, match="Render mock service"):
        validate_tms_startup_config()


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
    monkeypatch.setattr(settings, "allow_production_mock_tms", True)
    monkeypatch.setattr(settings, "enable_demo_mode", demo_enabled)

    with pytest.raises(RuntimeError, match="only valid"):
        validate_tms_startup_config()


def test_dellivery_requires_an_owner_configured_base_url(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "dellivery")
    monkeypatch.setattr(settings, "tms_use_mock", False)
    monkeypatch.setattr(settings, "dellivery_tms_base_url", "")

    with pytest.raises(RuntimeError, match="DELLIVERY_TMS_BASE_URL"):
        validate_tms_startup_config()


def test_production_dellivery_requires_https(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "dellivery")
    monkeypatch.setattr(settings, "tms_use_mock", False)
    monkeypatch.setattr(
        settings, "dellivery_tms_base_url", "http://tms.example.test"
    )

    with pytest.raises(RuntimeError, match="must use HTTPS"):
        validate_tms_startup_config()


def test_valid_configured_production_provider_is_selected(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "dellivery")
    monkeypatch.setattr(settings, "tms_use_mock", False)
    monkeypatch.setattr(
        settings, "dellivery_tms_base_url", "https://tms.example.test"
    )

    assert validate_tms_startup_config() == "dellivery"
