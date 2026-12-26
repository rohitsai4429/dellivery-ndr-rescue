import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

from app.core.config import Settings
from app.main import lifespan, settings


def test_startup_work_settings_default_to_disabled(monkeypatch):
    monkeypatch.delenv("ENABLE_STARTUP_RECOVERY", raising=False)
    monkeypatch.delenv("ENABLE_REMINDER_SCHEDULER", raising=False)

    config = Settings(
        database_url="postgresql+asyncpg://postgres:password@localhost/db",
        _env_file=None,
    )

    assert config.enable_startup_recovery is False
    assert config.enable_reminder_scheduler is False


def test_startup_work_settings_parse_explicit_false_environment(monkeypatch):
    monkeypatch.setenv("ENABLE_STARTUP_RECOVERY", "false")
    monkeypatch.setenv("ENABLE_REMINDER_SCHEDULER", "false")

    config = Settings(
        database_url="postgresql+asyncpg://postgres:password@localhost/db",
        _env_file=None,
    )

    assert config.enable_startup_recovery is False
    assert config.enable_reminder_scheduler is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("enable_recovery", "enable_scheduler"),
    [(False, False), (False, True), (True, False), (True, True)],
)
async def test_lifespan_controls_recovery_and_scheduler_independently(
    monkeypatch, enable_recovery, enable_scheduler
):
    recovery = AsyncMock()
    scheduler_started = asyncio.Event()

    async def wait_for_shutdown():
        scheduler_started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr("app.main.validate_tms_startup_config", lambda: None)
    monkeypatch.setattr("app.main.recover_stale_work", recovery)
    monkeypatch.setattr("app.main.reminder_scheduler", wait_for_shutdown)
    monkeypatch.setattr(settings, "enable_startup_recovery", enable_recovery)
    monkeypatch.setattr(settings, "enable_reminder_scheduler", enable_scheduler)

    async with lifespan(FastAPI()):
        if enable_scheduler:
            await asyncio.wait_for(scheduler_started.wait(), timeout=1)
        else:
            await asyncio.sleep(0)

    if enable_recovery:
        recovery.assert_awaited_once()
    else:
        recovery.assert_not_awaited()
    assert scheduler_started.is_set() is enable_scheduler
