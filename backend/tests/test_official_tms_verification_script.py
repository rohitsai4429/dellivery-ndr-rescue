import re
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.verify_official_tms import (
    _configured_base_url,
    _idempotency_key,
    _load_run_state,
    _reattempt_date,
    _response_shape,
)


def test_smoke_verification_requires_owner_configured_https_url(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "dellivery_tms_base_url", "")
    with pytest.raises(ValueError, match="DELLIVERY_TMS_BASE_URL"):
        _configured_base_url()

    monkeypatch.setattr(
        settings, "dellivery_tms_base_url", "https://sandbox.example.test/"
    )
    assert _configured_base_url() == "https://sandbox.example.test"


def test_reattempt_date_stays_within_allowed_window_and_avoids_sunday():
    sunday = date(2026, 12, 27)

    selected = date.fromisoformat(_reattempt_date(sunday))

    assert sunday <= selected <= date(2026, 12, 30)
    assert selected.weekday() != 6


def test_verification_keys_are_stable_and_response_summary_omits_values():
    key = _idempotency_key("run-id", "reattempt")
    summary = _response_shape(
        {"api_key": "must-not-appear", "items": [], "next_page": None}
    )

    assert key == _idempotency_key("run-id", "reattempt")
    assert re.fullmatch(r"[a-f0-9]{64}", key)
    assert summary == {
        "top_level_keys": ["api_key", "items", "next_page"],
        "field_types": {
            "api_key": "str",
            "items": "list",
            "next_page": "NoneType",
        },
    }
    assert "must-not-appear" not in repr(summary)


def test_verification_run_keeps_idempotency_inputs_persisted(tmp_path, monkeypatch):
    from scripts import verify_official_tms

    monkeypatch.setattr(
        verify_official_tms,
        "STATE_PATH",
        tmp_path / "verification-state.json",
    )

    first = _load_run_state(new_run=True)
    resumed = _load_run_state(new_run=False)

    assert resumed == first
    assert date.fromisoformat(first["reattempt_date"]).weekday() != 6
    assert (tmp_path / "verification-state.json").exists()
