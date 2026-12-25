import pytest

from app.services.action_executor import ActionExecutor


@pytest.mark.parametrize(
    ("remote", "action", "payload", "expected"),
    [
        (
            {
                "status": "REATTEMPT_SCHEDULED",
                "delivery_date": "2026-12-24",
                "delivery_slot": "morning",
            },
            "reschedule",
            {"delivery_date": "2026-12-24", "slot": "morning"},
            True,
        ),
        (
            {
                "status": "ADDRESS_UPDATED",
                "address": {"line1": "12 Main Road", "pincode": "560001"},
            },
            "update_address",
            {"line1": "12 Main Road", "pincode": "560001"},
            True,
        ),
        (
            {"status": "RTO_CONFIRMED"},
            "confirm_rto",
            {"reason": "Customer refused"},
            True,
        ),
        (
            {"status": "PREPAID_REQUESTED"},
            "switch_prepaid",
            {"confirmed": True},
            True,
        ),
        (
            {"status": "NDR_PENDING", "opted_out": True},
            "opt_out",
            {"reason": "Customer requested STOP"},
            True,
        ),
        (
            {
                "status": "REATTEMPT_SCHEDULED",
                "delivery_date": "2026-12-24",
                "delivery_slot": "evening",
            },
            "reschedule",
            {"delivery_date": "2026-12-24", "slot": "morning"},
            False,
        ),
    ],
)
def test_reconcile_only_when_remote_state_reflects_action(
    remote, action, payload, expected
):
    assert ActionExecutor._action_is_reflected(remote, action, payload) is expected
