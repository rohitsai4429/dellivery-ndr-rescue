import pytest

from app.agents.safety import safety_engine


def test_phone_masking():
    result = safety_engine.mask_pii("Call me on 9876543210")

    assert "9876543210" not in result.masked_text
    assert "[PHONE_" in result.masked_text


def test_email_masking():
    result = safety_engine.mask_pii("Email me at customer@example.com")

    assert "customer@example.com" not in result.masked_text


def test_pincode_masking():
    result = safety_engine.mask_pii("My pincode is 560066")

    assert "560066" not in result.masked_text


def test_known_customer_name():
    result = safety_engine.mask_pii(
        "My name is Rahul",
        known_values={"NAME": "Rahul"},
    )

    assert "Rahul" not in result.masked_text


def test_restore_pii():
    original = "My phone is 9876543210"

    result = safety_engine.mask_pii(original)

    restored = safety_engine.restore_pii(
        result.masked_text,
        result.pii_mapping,
    )

    assert restored == original


@pytest.mark.parametrize(
    "message",
    [
        "STOP",
        "Please stop messaging",
        "Unsubscribe",
        "Message mat karo",
        "stop bhejna band karo",
        "मैसेज मत करो",
        "செய்தி அனுப்ப வேண்டாம்",
    ],
)
def test_opt_out(message):
    assert safety_engine.detect_opt_out(message)


def test_normal_message():
    assert not safety_engine.detect_opt_out("Please deliver tomorrow")
    assert not safety_engine.detect_opt_out("Please stop wasting my time")
