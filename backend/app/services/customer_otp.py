import asyncio
import hashlib
import hmac
import secrets
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr
from uuid import uuid4

from sqlalchemy import select

from app.core.config import settings
from app.models.entities import Customer, CustomerOtpChallenge


class OtpUnavailable(Exception):
    pass


class OtpRateLimited(Exception):
    pass


class OtpDeliveryFailure(Exception):
    pass


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _digest(challenge_id: str, customer_id: str, code: str) -> str:
    secret = settings.otp_hmac_secret.get_secret_value()
    if len(secret) < 32:
        raise OtpUnavailable
    message = f"{challenge_id}:{customer_id}:{code}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


async def issue_customer_otp(db, customer: Customer, purpose: str) -> str:
    if not settings.smtp_username or not settings.smtp_password.get_secret_value() or not settings.smtp_from_email:
        raise OtpUnavailable
    now = datetime.now(UTC)
    locked_customer = await db.scalar(select(Customer).where(Customer.id == customer.id).with_for_update())
    if locked_customer is None:
        raise OtpUnavailable
    customer = locked_customer
    challenge = await db.scalar(select(CustomerOtpChallenge).where(CustomerOtpChallenge.customer_id == customer.id).with_for_update())
    if challenge and challenge.purpose == purpose and challenge.sent_at and now - _aware(challenge.sent_at) < timedelta(seconds=60):
        raise OtpRateLimited
    if challenge and now - _aware(challenge.send_window_started_at) < timedelta(hours=1) and challenge.send_count >= 5:
        raise OtpRateLimited
    code = f"{secrets.randbelow(1_000_000):06d}"
    if challenge is None:
        challenge = CustomerOtpChallenge(id=str(uuid4()), customer_id=customer.id, code_digest="", purpose=purpose, expires_at=now, sent_at=now, send_window_started_at=now, send_count=1)
        db.add(challenge)
    elif now - _aware(challenge.send_window_started_at) >= timedelta(hours=1):
        challenge.send_window_started_at = now
        challenge.send_count = 1
    else:
        challenge.send_count += 1
    challenge.purpose = purpose
    challenge.code_digest = _digest(challenge.id, customer.id, code)
    challenge.expires_at = now + timedelta(minutes=5)
    challenge.sent_at = now
    challenge.attempt_count = 0
    challenge.consumed_at = None
    await db.commit()
    try:
        message = EmailMessage()
        message["Subject"] = "Your Dellivery verification code"
        message["From"] = formataddr((settings.smtp_from_name, settings.smtp_from_email))
        message["To"] = customer.email
        message.set_content(f"Your Dellivery verification code is {code}. It expires in five minutes. If you did not request it, you can ignore this email.")
        await asyncio.to_thread(_send_email, message)
    except (OSError, smtplib.SMTPException):
        raise OtpDeliveryFailure from None
    return challenge.id


def _send_email(message: EmailMessage) -> None:
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        if settings.smtp_use_tls:
            server.starttls()
        server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        server.send_message(message)


async def verify_customer_otp(db, customer: Customer, challenge_id: str, code: str, purpose: str) -> bool:
    challenge = await db.scalar(select(CustomerOtpChallenge).where(CustomerOtpChallenge.id == challenge_id, CustomerOtpChallenge.customer_id == customer.id).with_for_update())
    if challenge is None or challenge.purpose != purpose or challenge.consumed_at is not None or _aware(challenge.expires_at) <= datetime.now(UTC) or challenge.attempt_count >= 5:
        return False
    challenge.attempt_count += 1
    valid = len(code) == 6 and hmac.compare_digest(challenge.code_digest, _digest(challenge.id, customer.id, code))
    if valid:
        challenge.consumed_at = datetime.now(UTC)
        if purpose == "verify":
            customer.email_verified_at = datetime.now(UTC)
    await db.commit()
    return valid
