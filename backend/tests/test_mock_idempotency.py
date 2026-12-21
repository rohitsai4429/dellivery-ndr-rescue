import sys
from pathlib import Path

import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2])
)

from mock_tms.store import TMSStore


@pytest.fixture
def store():
    instance = TMSStore()

    instance.shipments["TEST001"] = {
        "awb": "TEST001",
        "status": "NDR_PENDING",
        "opted_out": False,
        "actions": [],
    }

    return instance


def test_duplicate_write_is_prevented(store):
    payload = {
        "delivery_date": "2026-12-23",
        "slot": "morning",
    }

    first = store.execute_action(
        "TEST001", "reschedule", payload, "same-key"
    )

    second = store.execute_action(
        "TEST001", "reschedule", payload, "same-key"
    )

    assert first == second
    assert len(store.get_timeline("TEST001")) == 1


def test_conflicting_idempotency_key(store):
    store.execute_action(
        "TEST001",
        "reschedule",
        {"delivery_date": "2026-12-23", "slot": "morning"},
        "same-key",
    )

    with pytest.raises(ValueError):
        store.execute_action(
            "TEST001",
            "reschedule",
            {"delivery_date": "2026-12-23", "slot": "evening"},
            "same-key",
        )