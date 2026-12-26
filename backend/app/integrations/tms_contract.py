"""Provider-neutral TMS contracts and normalized values.

Provider-specific field names and authentication belong in adapters. These
models describe the application's stable semantic surface; unknown vendor
fields are retained as extras for adapter diagnostics/mapping.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any, Literal, Protocol, runtime_checkable

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class TMSModel(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class DeliveryAttempt(TMSModel):
    attempt_id: str | None = None
    awb: str
    attempt_number: int | None = Field(default=None, ge=1)
    attempted_at: datetime | None = None
    outcome: str | None = None
    reason: str | None = None


class Shipment(TMSModel):
    awb: str
    status: str
    ndr_reason: str | None = None
    delivery_attempts: list[DeliveryAttempt] = Field(default_factory=list)
    timeline: list[dict[str, Any]] = Field(default_factory=list)


class NDREvent(TMSModel):
    event_id: str | None = None
    ndr_id: str | None = None
    awb: str
    reason_code: str | None = None
    occurred_at: datetime | None = None
    status: str | None = None


class Page(BaseModel):
    model_config = ConfigDict(extra="allow")

    items: list[Any]
    page: int | None = Field(default=None, ge=1)
    page_size: int | None = Field(default=None, ge=1)
    total: int | None = Field(default=None, ge=0)
    next_cursor: str | None = None
    next_page: int | str | None = None


class NDRQuery(BaseModel):
    status: str = "open"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=500)
    awb: str | None = None


class StatusUpdate(TMSModel):
    awb: str
    status: str
    reason: str | None = None
    effective_at: datetime | None = None


class RescheduleRequest(TMSModel):
    awb: str
    delivery_date: date
    slot: str
    note: str | None = None


class AddressChange(TMSModel):
    awb: str
    line1: str
    landmark: str | None = None
    city: str
    pincode: str


class PrepaidConversion(TMSModel):
    awb: str
    customer_confirmed: bool


class RTOConfirmation(TMSModel):
    awb: str
    reason: str


class Serviceability(TMSModel):
    pincode: str
    serviceable: bool


class ActionResult(TMSModel):
    success: bool
    status: str | None = None
    provider_reference: str | None = None


class ReattemptPayload(BaseModel):
    date: date
    slot: Literal["morning", "afternoon", "evening"]
    note: str


class AddressUpdatePayload(BaseModel):
    line1: str = Field(min_length=3)
    landmark: str = Field(min_length=2)
    city: str = Field(min_length=2)
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")


class PaymentModePayload(BaseModel):
    mode: Literal["prepaid"] = "prepaid"


class RTOPayload(BaseModel):
    reason: str = Field(min_length=1)


class EmptyWritePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SandboxNDRPayload(BaseModel):
    reason_code: str = Field(min_length=1, max_length=100)
    language: str = Field(min_length=1, max_length=20)
    customer_name: str = Field(min_length=1, max_length=150)


class WebhookRegistrationRequest(TMSModel):
    url: str
    idempotency_key: str


class WebhookRegistrationResult(TMSModel):
    registered: bool
    provider_reference: str | None = None


class SandboxTenantProvisionRequest(BaseModel):
    name: str = Field(min_length=1, max_length=150)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Tenant name must not be blank")
        return name


class SandboxTenantProvisionResponse(BaseModel):
    tenant_id: str | None = None
    name: str | None = None
    api_key: SecretStr
    simulated: bool = False

    model_config = ConfigDict(extra="allow")


class NDRCreatedWebhookData(BaseModel):
    awb: str = Field(min_length=1, max_length=100)
    reason_code: str | None = None
    language: str | None = None

    @field_validator("awb")
    @classmethod
    def normalize_awb(cls, value: str) -> str:
        awb = value.strip()
        if not awb:
            raise ValueError("AWB must not be blank")
        return awb

    model_config = ConfigDict(extra="allow")


class NDRCreatedWebhook(BaseModel):
    event: Literal["ndr.created"]
    data: NDRCreatedWebhookData

    model_config = ConfigDict(extra="allow")


class WebhookVerification(TMSModel):
    verified: bool
    mechanism: str
    event_id: str | None = None
    reason: str | None = None


class TMSProviderError(httpx.HTTPError):
    """Normalized provider failure; never include credentials or raw PII."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        retry_after_seconds: float | None = None,
        status_code: int | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds
        self.status_code = status_code


class TMSAuthenticationError(TMSProviderError):
    def __init__(self, message: str = "TMS authentication failed"):
        super().__init__("authentication", message, status_code=401)


class TMSNotFoundError(TMSProviderError):
    def __init__(self, message: str = "TMS resource was not found"):
        super().__init__("not_found", message, status_code=404)


class TMSRateLimitError(TMSProviderError):
    def __init__(self, retry_after_seconds: float | None = None):
        super().__init__(
            "rate_limited",
            "TMS request was rate limited",
            retryable=True,
            retry_after_seconds=retry_after_seconds,
            status_code=429,
        )


class TMSUnavailableError(TMSProviderError):
    def __init__(
        self,
        message: str = "TMS is temporarily unavailable",
        *,
        status_code: int | None = None,
    ):
        super().__init__(
            "unavailable", message, retryable=True, status_code=status_code
        )


class TMSContractError(TMSProviderError):
    def __init__(self, message: str = "TMS response did not match the adapter contract"):
        super().__init__("contract_error", message)


class TMSUnsupportedOperation(TMSProviderError):
    def __init__(self, operation: str):
        super().__init__("unsupported_operation", f"TMS operation is unsupported: {operation}")


@runtime_checkable
class TMSAdapter(Protocol):
    """Stable semantic surface each installed provider adapter must implement."""

    async def fetch_shipment(self, awb: str) -> Shipment: ...

    async def list_ndrs(self, query: NDRQuery) -> Page: ...

    async def get_delivery_attempts(self, awb: str) -> list[DeliveryAttempt]: ...

    async def update_status(self, request: StatusUpdate, idempotency_key: str) -> ActionResult: ...

    async def reschedule_delivery(self, request: RescheduleRequest, idempotency_key: str) -> ActionResult: ...

    async def change_address(self, request: AddressChange, idempotency_key: str) -> ActionResult: ...

    async def convert_to_prepaid(self, request: PrepaidConversion, idempotency_key: str) -> ActionResult: ...

    async def confirm_rto(self, request: RTOConfirmation, idempotency_key: str) -> ActionResult: ...

    async def opt_out(self, awb: str, idempotency_key: str) -> ActionResult: ...

    async def check_serviceability(self, pincode: str) -> Serviceability: ...

    async def register_webhook_contract(
        self, request: WebhookRegistrationRequest
    ) -> WebhookRegistrationResult: ...

    async def verify_webhook(
        self, headers: Mapping[str, str], raw_body: bytes, verification_context: Mapping[str, str]
    ) -> WebhookVerification: ...

    async def close(self) -> None: ...


def verify_hmac_sha256(raw_body: bytes, supplied_signature: str, secret: str) -> bool:
    """Generic helper for adapters whose documented contract uses HMAC-SHA256.

    This is not asserted as the official Dellivery provider's signature scheme.
    The adapter must follow its provider documentation for header, prefix,
    canonical bytes, timestamp/replay checks, and secret rotation.
    """
    if not supplied_signature or not secret:
        return False
    normalized = supplied_signature.removeprefix("sha256=")
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(normalized, expected)
