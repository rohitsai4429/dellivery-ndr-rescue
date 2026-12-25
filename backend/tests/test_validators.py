from datetime import date

import pytest

from app.agents.validators import business_validator

TODAY = date(2026, 12, 24)


@pytest.mark.parametrize(
    "delivery_date, slot, expected",
    [
        ("2026-12-24", "morning", True),
        ("2026-12-25", "afternoon", True),
        ("2026-12-26", "evening", True),
        ("2026-12-27", "morning", False),
        ("2026-12-28", "morning", False),
        ("2026-12-23", "morning", False),
        ("2026-12-25", "midnight", False),
        ("invalid-date", "morning", False),
    ],
)
def test_reschedule(delivery_date, slot, expected):

    result = business_validator.validate(
        "reschedule",
        {
            "delivery_date": delivery_date,
            "slot": slot,
        },
        today=TODAY,
    )

    assert result.valid == expected


@pytest.mark.parametrize(
    "pincode, expected",
    [
        ("560066", True),
        ("12345", False),
        ("000000", False),
        ("ABCDEF", False),
        ("1234567", False),
    ],
)
def test_address_validation(pincode, expected):

    result = business_validator.validate(
        "update_address",
        {
            "line1": "House 24, Main Road",
            "landmark": "Near Metro",
            "city": "Bengaluru",
            "pincode": pincode,
        },
    )

    assert result.valid == expected


def test_missing_fields():

    result = business_validator.validate(
        "reschedule",
        {"slot": "morning"},
    )

    assert result.valid is False
    assert "delivery_date" in result.missing_fields


def test_unknown_action():

    result = business_validator.validate(
        "issue_refund",
        {},
    )

    assert result.valid is False


def test_valid_rto():

    result = business_validator.validate(
        "confirm_rto",
        {"reason": "Customer refused the order"},
    )

    assert result.valid is True
