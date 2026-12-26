"""Configuration-driven TMS adapter registry.

Third-party adapter packages expose a factory through the
``dellivery.tms_adapters`` Python entry-point group. Importing a provider is
explicitly driven by ``TMS_PROVIDER``; no network discovery is performed.
"""

from __future__ import annotations

from collections.abc import Callable
from importlib.metadata import entry_points
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlparse

from app.core.config import settings
from app.integrations.tms_contract import TMSAdapter

AdapterFactory = Callable[..., TMSAdapter]
_factories: dict[str, AdapterFactory] = {}
_entrypoints_loaded = False


def register_tms_adapter(name: str, factory: AdapterFactory) -> None:
    normalized = name.strip().lower()
    if not normalized or normalized in {
        "mock",
        "legacy-http-contract",
        "dellivery",
    }:
        raise ValueError("Provider name is empty or reserved")
    if normalized in _factories:
        raise ValueError(f"TMS adapter is already registered: {normalized}")
    _factories[normalized] = factory


def _load_entrypoints() -> None:
    global _entrypoints_loaded
    if _entrypoints_loaded:
        return
    _entrypoints_loaded = True
    for entrypoint in entry_points(group="dellivery.tms_adapters"):
        name = entrypoint.name.strip().lower()
        if name and name not in {"mock", "legacy-http-contract", "dellivery"}:
            _factories.setdefault(name, entrypoint.load())


def configured_tms_provider() -> str:
    configured = settings.tms_provider.strip().lower()
    if configured:
        return configured
    # Compatibility for existing development and test environments.
    return "mock" if settings.tms_use_mock else "legacy-http-contract"


def is_tms_adapter_registered(name: str) -> bool:
    normalized = name.strip().lower()
    if normalized in {"mock", "legacy-http-contract", "dellivery"}:
        return True
    _load_entrypoints()
    return normalized in _factories


def registered_tms_adapters() -> tuple[str, ...]:
    _load_entrypoints()
    return tuple(
        sorted({"mock", "legacy-http-contract", "dellivery", *_factories.keys()})
    )


def validate_tms_startup_config() -> str:
    provider = configured_tms_provider()
    is_production = settings.app_env.strip().lower() in {"prod", "production"}
    demo_mock_allowed = (
        is_production
        and provider == "mock"
        and settings.tms_use_mock
        and settings.tms_mock_in_process
        and settings.enable_demo_mode
        and settings.allow_production_mock_tms
    )
    if settings.allow_production_mock_tms and not demo_mock_allowed:
        raise RuntimeError(
            "ALLOW_PRODUCTION_MOCK_TMS is only valid for an explicitly enabled "
            "production mock demo"
        )
    if is_production:
        if (settings.tms_use_mock or provider == "mock") and not demo_mock_allowed:
            raise RuntimeError(
                "Production startup refused: mock TMS requires "
                "ALLOW_PRODUCTION_MOCK_TMS=true, ENABLE_DEMO_MODE=true, "
                "TMS_MOCK_IN_PROCESS=true, and MOCK_TMS_SYNTHETIC_ONLY=true"
            )
        if not settings.tms_provider.strip():
            raise RuntimeError(
                "Production startup refused: TMS_PROVIDER must select an installed adapter"
            )
        if not is_tms_adapter_registered(provider):
            raise RuntimeError(
                f"Production startup refused: TMS adapter is not installed: {provider}"
            )
    if settings.tms_mock_in_process and provider != "mock":
        raise RuntimeError("TMS_MOCK_IN_PROCESS=true requires TMS_PROVIDER=mock")
    if settings.tms_mock_in_process and not settings.mock_tms_synthetic_only:
        raise RuntimeError(
            "TMS_MOCK_IN_PROCESS=true requires MOCK_TMS_SYNTHETIC_ONLY=true"
        )
    if provider == "dellivery":
        base_url = settings.dellivery_tms_base_url.strip()
        parsed_url = urlparse(base_url)
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.hostname:
            raise RuntimeError(
                "Dellivery TMS selected but DELLIVERY_TMS_BASE_URL is not a valid URL"
            )
        if is_production and parsed_url.scheme != "https":
            raise RuntimeError("Production Dellivery TMS base URL must use HTTPS")
    if provider == "mock" and settings.tms_mock_in_process:
        from app.integrations.in_process_mock import get_in_process_mock_app

        get_in_process_mock_app()
    elif provider == "mock":
        mock_url = settings.tms_mock_url.strip()
        parsed_mock_url = urlparse(
            mock_url if "://" in mock_url else f"http://{mock_url}"
        )
        if (
            parsed_mock_url.scheme not in {"http", "https"}
            or not parsed_mock_url.hostname
        ):
            raise RuntimeError("Mock TMS requires a valid TMS_MOCK_URL")
        if is_production:
            hostname = parsed_mock_url.hostname.lower()
            try:
                is_loopback = ip_address(hostname).is_loopback
            except ValueError:
                is_loopback = hostname == "localhost"
            if is_loopback:
                raise RuntimeError(
                    "Production Mock TMS URL must target the configured Render mock service"
                )
    return provider


def create_tms_adapter(
    *, api_key: str | None = None, bearer_auth: bool = True
) -> TMSAdapter | Any:
    provider = configured_tms_provider()
    if provider in {"mock", "legacy-http-contract"}:
        if provider == "mock" and not settings.tms_use_mock:
            raise RuntimeError("TMS_PROVIDER=mock conflicts with TMS_USE_MOCK=false")
        if provider == "legacy-http-contract" and settings.tms_use_mock:
            raise RuntimeError(
                "TMS_PROVIDER=legacy-http-contract conflicts with TMS_USE_MOCK=true"
            )
        from app.integrations.tms_client import MockTMSAdapter

        return MockTMSAdapter(
            api_key=api_key,
            _bearer_auth=bearer_auth,
            provider_name=provider,
        )

    if provider == "dellivery":
        if settings.tms_use_mock:
            raise RuntimeError("TMS_PROVIDER=dellivery conflicts with TMS_USE_MOCK=true")
        from app.integrations.tms_client import DelliveryTMSAdapter

        return DelliveryTMSAdapter(api_key=api_key)

    _load_entrypoints()
    factory = _factories.get(provider)
    if factory is None:
        raise RuntimeError(f"TMS adapter is not installed: {provider}")
    adapter = factory(api_key=api_key, settings=settings)
    if not isinstance(adapter, TMSAdapter):
        raise TypeError(
            f"TMS adapter {provider} does not implement the provider-neutral contract"
        )
    return adapter
