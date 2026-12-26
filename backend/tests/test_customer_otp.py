from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from app.core.config import settings
from app.models.entities import Customer, CustomerOtpChallenge
from app.services.customer_otp import (
    BREVO_SEND_EMAIL_URL,
    OtpDeliveryFailure,
    OtpUnavailable,
    _digest,
    issue_customer_otp,
    verify_customer_otp,
)


class FakeDb:
    def __init__(self, challenge):
        self.challenge = challenge
        self.commits = 0

    async def scalar(self, _query):
        return self.challenge

    async def commit(self):
        self.commits += 1


class IssueFakeDb:
    def __init__(self, customer):
        self.customer = customer
        self.challenge = None
        self.added = []
        self.commits = 0

    async def scalar(self, query):
        if "customers" in str(query):
            return self.customer
        return self.challenge

    def add(self, value):
        self.added.append(value)
        self.challenge = value

    async def commit(self):
        self.commits += 1


def _customer():
    return Customer(
        id="customer-id",
        tenant_id="tenant-id",
        email="customer@example.com",
        password_hash="",
        name="Customer",
    )


@pytest.mark.asyncio
async def test_customer_otp_uses_brevo_api_without_logging_otp_or_api_key(
    monkeypatch, caplog
):
    customer = _customer()
    db = IssueFakeDb(customer)
    monkeypatch.setattr(settings, "otp_hmac_secret", type(settings.otp_hmac_secret)("s" * 40))
    monkeypatch.setattr(settings, "otp_email_provider", "brevo")
    monkeypatch.setattr(settings, "brevo_api_key", type(settings.brevo_api_key)("brevo-secret"))
    monkeypatch.setattr(settings, "brevo_sender_email", "verified@example.com")
    monkeypatch.setattr(settings, "brevo_sender_name", "Dellivery Demo")
    monkeypatch.setattr("app.services.customer_otp.secrets.randbelow", lambda _: 123)

    with respx.mock(assert_all_called=True) as router:
        route = router.post(BREVO_SEND_EMAIL_URL).mock(
            return_value=httpx.Response(201, json={"messageId": "accepted"})
        )
        challenge_id = await issue_customer_otp(db, customer, "verify")

    request = route.calls.last.request
    payload = request.content.decode()
    assert challenge_id == db.added[0].id
    assert request.headers["api-key"] == "brevo-secret"
    assert "customer@example.com" in payload
    assert "verified@example.com" in payload
    assert "000123" in payload
    assert "brevo-secret" not in caplog.text
    assert "000123" not in caplog.text


@pytest.mark.asyncio
async def test_brevo_failure_is_fail_closed_without_smtp_fallback(monkeypatch):
    customer = _customer()
    db = IssueFakeDb(customer)
    monkeypatch.setattr(settings, "otp_hmac_secret", type(settings.otp_hmac_secret)("s" * 40))
    monkeypatch.setattr(settings, "otp_email_provider", "brevo")
    monkeypatch.setattr(settings, "brevo_api_key", type(settings.brevo_api_key)("brevo-secret"))
    monkeypatch.setattr(settings, "brevo_sender_email", "verified@example.com")
    monkeypatch.setattr(settings, "smtp_username", "smtp-user")
    monkeypatch.setattr(settings, "smtp_password", type(settings.smtp_password)("smtp-password"))
    monkeypatch.setattr(settings, "smtp_from_email", "smtp@example.com")
    monkeypatch.setattr(
        "app.services.customer_otp._send_email",
        lambda _message: pytest.fail("Brevo failure must not fall back to SMTP"),
    )
    monkeypatch.setattr("app.services.customer_otp.secrets.randbelow", lambda _: 456)

    with respx.mock(assert_all_called=True) as router:
        router.post(BREVO_SEND_EMAIL_URL).mock(
            return_value=httpx.Response(401, json={"message": "unauthorized"})
        )
        with pytest.raises(OtpDeliveryFailure):
            await issue_customer_otp(db, customer, "verify")

    assert db.commits == 1


@pytest.mark.asyncio
async def test_brevo_missing_credentials_does_not_fall_back_to_smtp(monkeypatch):
    db = IssueFakeDb(_customer())
    monkeypatch.setattr(settings, "otp_email_provider", "brevo")
    monkeypatch.setattr(settings, "brevo_api_key", type(settings.brevo_api_key)(""))
    monkeypatch.setattr(settings, "brevo_sender_email", "")
    monkeypatch.setattr(settings, "smtp_username", "smtp-user")
    monkeypatch.setattr(settings, "smtp_password", type(settings.smtp_password)("smtp-password"))
    monkeypatch.setattr(settings, "smtp_from_email", "smtp@example.com")

    with pytest.raises(OtpUnavailable):
        await issue_customer_otp(db, _customer(), "verify")

    assert db.commits == 0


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
