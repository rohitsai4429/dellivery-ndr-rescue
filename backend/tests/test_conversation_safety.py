from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.agents.nodes import process_conversation_turn
from app.agents.safety import safety_engine


def _pending_reschedule_state(message: str = "") -> dict:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    next_delivery = today + timedelta(days=1)
    if next_delivery.weekday() == 6:
        next_delivery += timedelta(days=1)
    next_delivery_date = next_delivery.isoformat()
    return {
        "customer_message": message,
        "language": "en",
        "ndr_reason": "CUSTOMER_NOT_REACHABLE",
        "pending_action": "reschedule",
        "pending_payload": {
            "delivery_date": next_delivery_date,
            "slot": "morning",
        },
        "confirmation_received": False,
        "replies": [],
    }


@pytest.mark.asyncio
async def test_explicit_negative_cannot_confirm_pending_action():
    state = await process_conversation_turn(
        _pending_reschedule_state("No, I did not say yes")
    )

    assert state["intent"] == "reject"
    assert state["confirmation_received"] is False
    assert state["pending_action"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", ["yes", "haan", "हाँ सही है", "ஆம் சரி"])
async def test_supported_exact_affirmations_confirm_pending_action(reply):
    state = await process_conversation_turn(_pending_reschedule_state(reply))

    assert state["confirmation_received"] is True
    assert state["pending_action"] == "reschedule"


@pytest.mark.asyncio
async def test_confirmation_like_date_request_is_parsed_before_confirmation():
    state = await process_conversation_turn(
        _pending_reschedule_state("Yes, day after tomorrow evening")
    )
    expected_date = (
        datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=2)
    ).isoformat()

    assert state["pending_payload"] == {
        "delivery_date": expected_date,
        "slot": "evening",
    }
    assert state["confirmation_received"] is False


@pytest.mark.asyncio
async def test_partial_address_update_collects_pincode_before_confirmation():
    state = {
        **_pending_reschedule_state(),
        "pending_action": None,
        "pending_payload": {},
        "city": "Chennai",
    }

    state["customer_message"] = (
        "Address is wrong. B-17, Green Park Extension, near City Market, pincode 11001"
    )
    state = await process_conversation_turn(state)
    assert state["pending_action"] == "update_address"
    assert state["confirmation_received"] is False
    assert state["pending_payload"]["line1"].startswith("B-17")

    state["customer_message"] = "Sorry, 560001"
    state = await process_conversation_turn(state)
    assert state["pending_payload"]["pincode"] == "560001"
    assert state["intent"] == "update_address"
    assert state["confirmation_received"] is False

    state["customer_message"] = "Yes, correct"
    state = await process_conversation_turn(state)
    assert state["confirmation_received"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("message", "reason", "action"),
    [
        ("Send me a UPI link, I will pay now", "COD_NOT_READY", "switch_prepaid"),
        ("I don't want it anymore, return it", "CUSTOMER_REFUSED", "confirm_rto"),
        ("Nahi chahiye ab, wapas le jao", "CUSTOMER_REFUSED", "confirm_rto"),
        ("நான் இதை ஆர்டர் செய்யவில்லை. ரத்து செய்யுங்கள்.", "CUSTOMER_REFUSED", "confirm_rto"),
        ("Can you recommend a good phone?", "CUSTOMER_NOT_REACHABLE", None),
        ("இன்று மேட்ச் யார் ஜெயித்தார்?", "CUSTOMER_NOT_REACHABLE", None),
        ("Tum log bekaar ho, dimaag mat khao", "CUSTOMER_NOT_REACHABLE", None),
    ],
)
async def test_common_multilingual_intents(message, reason, action):
    state = {
        **_pending_reschedule_state(message),
        "ndr_reason": reason,
        "pending_action": None,
        "pending_payload": {},
    }

    state = await process_conversation_turn(state)

    if action:
        assert state["pending_action"] == action
    else:
        assert state["intent"] in {"off_topic", "abuse"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("STOP", True),
        ("Please stop messaging", True),
        ("stop wasting my time", False),
        ("Please stop wasting my time", False),
    ],
)
def test_stop_detection_requires_opt_out_intent(text, expected):
    assert safety_engine.detect_opt_out(text) is expected
