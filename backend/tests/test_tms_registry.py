import pytest

from app.core.config import settings
from app.integrations.tms_registry import validate_tms_startup_config


def test_production_refuses_mock_tms(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "tms_provider", "mock")
    monkeypatch.setattr(settings, "tms_use_mock", True)

    with pytest.raises(RuntimeError, match="mock TMS mode"):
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
