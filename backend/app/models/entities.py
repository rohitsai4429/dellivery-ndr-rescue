import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.credentials import EncryptedJSON
from app.core.database import Base


def generate_id():
    return str(uuid.uuid4())


def utc_now():
    return datetime.now(UTC)


class Brand(Base):
    __tablename__ = "brands"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_brands_tenant_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    tenant_id: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(150))
    tone: Mapped[str] = mapped_column(String(50), default="professional")
    allowed_actions: Mapped[list] = mapped_column(JSON, default=list)
    supported_languages: Mapped[list] = mapped_column(JSON, default=list)
    reminder_interval_minutes: Mapped[int] = mapped_column(Integer, default=30)
    messaging_preferences: Mapped[dict] = mapped_column(JSON, default=dict)


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_customers_tenant_email"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    email: Mapped[str] = mapped_column(String(200), index=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    name: Mapped[str] = mapped_column(String(150))
    phone_masked: Mapped[str] = mapped_column(String(30), default="")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CustomerIdentity(Base):
    __tablename__ = "customer_identities"
    __table_args__ = (UniqueConstraint("provider", "subject", name="uq_customer_identity_provider_subject"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="google")
    subject: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CustomerOtpChallenge(Base):
    __tablename__ = "customer_otp_challenges"
    __table_args__ = (UniqueConstraint("customer_id", name="uq_customer_otp_customer"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    code_digest: Mapped[str] = mapped_column(String(64))
    purpose: Mapped[str] = mapped_column(String(24), default="verify")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    send_window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    send_count: Mapped[int] = mapped_column(Integer, default=1)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CustomerChatMessage(Base):
    __tablename__ = "customer_chat_messages"
    __table_args__ = (
        Index("ix_customer_chat_messages_customer_created", "customer_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE")
    )
    sender: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class Shipment(Base):
    __tablename__ = "shipments"
    __table_args__ = (UniqueConstraint("tenant_id", "awb"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    tenant_id: Mapped[str] = mapped_column(String(100))
    awb: Mapped[str] = mapped_column(String(100), index=True)

    brand_id: Mapped[str | None] = mapped_column(ForeignKey("brands.id"), nullable=True)
    customer_id: Mapped[str | None] = mapped_column(
        ForeignKey("customers.id"), nullable=True, index=True
    )

    ndr_reason: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(50), default="pending")
    preferred_language: Mapped[str | None] = mapped_column(String(20))
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), index=True)

    language: Mapped[str] = mapped_column(String(20), default="en")
    status: Mapped[str] = mapped_column(String(50), default="active")
    state: Mapped[dict] = mapped_column(EncryptedJSON, default=dict)
    encrypted_tms_credential: Mapped[str | None] = mapped_column(Text, nullable=True)

    human_takeover: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_count: Mapped[int] = mapped_column(Integer, default=0)

    reminder_due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )

    sender: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class TMSAction(Base):
    __tablename__ = "tms_actions"
    __table_args__ = (
        Index(
            "uq_tms_actions_active_shipment",
            "shipment_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'executing', 'uncertain')"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), index=True)

    action_type: Mapped[str] = mapped_column(String(50))
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)

    payload: Mapped[dict] = mapped_column(EncryptedJSON, default=dict)
    response: Mapped[dict | None] = mapped_column(EncryptedJSON, nullable=True)

    status: Mapped[str] = mapped_column(String(30), default="pending")
    retry_count: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class TenantTMSCredential(Base):
    __tablename__ = "tenant_tms_credentials"

    tenant_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    provider_tenant_id: Mapped[str | None] = mapped_column(String(150), nullable=True)
    encrypted_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(30), default="provisioning")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class Reminder(Base):
    __tablename__ = "reminders"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id", "reminder_number", name="uq_reminder_attempt"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )
    reminder_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class VoiceCall(Base):
    __tablename__ = "voice_calls"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id", "call_number", name="uq_voice_call_attempt"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), index=True)
    call_number: Mapped[int] = mapped_column(Integer, default=1)
    language: Mapped[str] = mapped_column(String(20), default="en")
    provider: Mapped[str] = mapped_column(String(30), default="simulated")
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(30), default="completed")
    outcome: Mapped[str | None] = mapped_column(String(50), nullable=True)
    transcript_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), index=True)

    event_type: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class TMSWebhookRegistration(Base):
    __tablename__ = "tms_webhook_registrations"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_tms_webhook_registrations_tenant"),
        UniqueConstraint("token_hash", name="uq_tms_webhook_registrations_token"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    token_hash: Mapped[str] = mapped_column(String(64))
    encrypted_token: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="registering")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class TMSWebhookEvent(Base):
    __tablename__ = "tms_webhook_events"
    __table_args__ = (
        UniqueConstraint(
            "webhook_id",
            "event_hash",
            name="uq_tms_webhook_event_delivery",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_id)
    webhook_id: Mapped[str] = mapped_column(
        ForeignKey("tms_webhook_registrations.id"), index=True
    )
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    event_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(EncryptedJSON)
    processing_status: Mapped[str] = mapped_column(
        String(40), default="awaiting_contract_validation"
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
