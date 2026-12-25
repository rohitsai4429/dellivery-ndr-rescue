from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import settings
from app.models.entities import Customer, CustomerOtpChallenge
from app.services.customer_otp import _digest, verify_customer_otp


class FakeDb:
    def __init__(self, challenge):
        self.challenge = challenge
        self.commits = 0

    async def scalar(self, _query):
        return self.challenge

    async def commit(self):
        self.commits += 1


@pytest.mark.asyncio
async def test_customer_otp_is_six_digits_single_use_and_marks_email_verified(monkeypatch):
    monkeypatch.setattr(settings, "otp_hmac_secret", type(settings.otp_hmac_secret)("s" * 40))
    customer = Customer(id="customer-id", tenant_id="tenant-id", email="customer@example.com", password_hash="", name="Customer")
    challenge = CustomerOtpChallenge(
        id="challenge-id", customer_id=customer.id, code_digest=_digest("challenge-id", customer.id, "123456"),
        purpose="verify", expires_at=datetime.now(UTC) + timedelta(minutes=5), attempt_count=0,
        sent_at=datetime.now(UTC), send_window_started_at=datetime.now(UTC), send_count=1,
    )
    db = FakeDb(challenge)
    assert await verify_customer_otp(db, customer, challenge.id, "123456", "verify")
    assert customer.email_verified_at is not None
    assert challenge.consumed_at is not None
    assert db.commits == 1
    assert not await verify_customer_otp(db, customer, challenge.id, "123456", "verify")


@pytest.mark.asyncio
async def test_customer_otp_rejects_wrong_code_and_wrong_purpose(monkeypatch):
    monkeypatch.setattr(settings, "otp_hmac_secret", type(settings.otp_hmac_secret)("s" * 40))
    customer = Customer(id="customer-id", tenant_id="tenant-id", email="customer@example.com", password_hash="", name="Customer")
    challenge = CustomerOtpChallenge(
        id="challenge-id", customer_id=customer.id, code_digest=_digest("challenge-id", customer.id, "654321"),
        purpose="reset", expires_at=datetime.now(UTC) + timedelta(minutes=5), attempt_count=0,
        sent_at=datetime.now(UTC), send_window_started_at=datetime.now(UTC), send_count=1,
    )
    db = FakeDb(challenge)
    assert not await verify_customer_otp(db, customer, challenge.id, "654321", "login")
    assert not await verify_customer_otp(db, customer, challenge.id, "000000", "reset")
    assert challenge.attempt_count == 1
