import asyncio
import hashlib
import hmac
import random
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.integrations.rate_limiter import RateLimiter
from app.integrations.tms_contract import (
    ActionResult,
    AddressChange,
    AddressUpdatePayload,
    DeliveryAttempt,
    EmptyWritePayload,
    NDREvent,
    NDRQuery,
    Page,
    PaymentModePayload,
    PrepaidConversion,
    ReattemptPayload,
    RescheduleRequest,
    RTOConfirmation,
    RTOPayload,
    SandboxNDRPayload,
    SandboxTenantProvisionRequest,
    SandboxTenantProvisionResponse,
    Serviceability,
    Shipment,
    StatusUpdate,
    TMSAuthenticationError,
    TMSContractError,
    TMSNotFoundError,
    TMSProviderError,
    TMSRateLimitError,
    TMSUnavailableError,
    TMSUnsupportedOperation,
    WebhookRegistrationRequest,
    WebhookRegistrationResult,
    WebhookVerification,
)

_limiters: dict[tuple[str, str], RateLimiter] = {}


class MockTMSAdapter:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        _bearer_auth: bool = True,
        provider_name: str | None = None,
    ):
        resolved_api_key = settings.tms_api_key if api_key is None else api_key
        if not resolved_api_key or not resolved_api_key.strip():
            raise ValueError("A non-empty TMS API key is required")
        self.api_key = resolved_api_key.strip()

        self.provider_name = provider_name or (
            "mock" if settings.tms_use_mock else "legacy-http-contract"
        )
        configured_base_url = (
            (
                "http://in-process.mock"
                if settings.tms_mock_in_process
                else settings.tms_mock_url
            )
            if self.provider_name == "mock"
            else (
                settings.dellivery_tms_base_url
                if self.provider_name == "dellivery"
                else settings.tms_base_url
            )
        ).rstrip("/")
        if not configured_base_url:
            raise ValueError("TMS base URL is not configured")
        self.base_url = (
            configured_base_url
            if "://" in configured_base_url
            else f"http://{configured_base_url}"
        )
        limiter_key = (
            self.base_url,
            hashlib.sha256(self.api_key.encode()).hexdigest(),
        )
        self.limiter = _limiters.setdefault(
            limiter_key,
            RateLimiter(settings.tms_rate_limit),
        )
        headers = (
            {"Authorization": f"Bearer {self.api_key}"} if _bearer_auth else {}
        )
        transport = None
        if self.provider_name == "mock" and settings.tms_mock_in_process:
            from app.integrations.in_process_mock import get_in_process_mock_app

            transport = httpx.ASGITransport(app=get_in_process_mock_app())
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=settings.tms_timeout_seconds,
            headers=headers,
            transport=transport,
        )

    async def create_sandbox_tenant(
        self,
        name: str,
        idempotency_key: str,
    ) -> SandboxTenantProvisionResponse:
        request = SandboxTenantProvisionRequest(name=name)
        result = await self.request(
            "POST",
            "/v1/sandbox/tenants",
            json=request.model_dump(),
            idempotency_key=idempotency_key,
        )
        return SandboxTenantProvisionResponse.model_validate(result)

    @staticmethod
    def _retry_after_seconds(value: str | None) -> float | None:
        if not value:
            return None
        try:
            return max(0.0, float(value))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=UTC)
                return max(0.0, (retry_at - datetime.now(UTC)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                return None

    async def request(
        self,
        method: str,
        path: str,
        *,
        idempotency_key: str | None = None,
        parse_json: bool = True,
        **kwargs,
    ) -> dict:
        method = method.upper()
        if method not in {"GET", "HEAD", "OPTIONS"} and not idempotency_key:
            raise ValueError("Write requests require an idempotency key")

        headers = dict(kwargs.pop("headers", {}))
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        max_attempts = settings.tms_max_retries + 1
        for attempt in range(max_attempts):
            await self.limiter.acquire()
            delay = min(30, min(2**attempt, 30) + random.uniform(0, 0.5))
            try:
                response = await self.client.request(
                    method,
                    path,
                    headers=headers,
                    **kwargs,
                )
                if response.status_code == 429:
                    retry_after = self._retry_after_seconds(
                        response.headers.get("Retry-After")
                    )
                    if retry_after is not None:
                        delay = min(60, max(delay, retry_after))
                elif response.status_code < 500:
                    if response.is_error and self.provider_name == "dellivery":
                        self._raise_normalized_error(response)
                    response.raise_for_status()
                    if not parse_json:
                        return {}
                    if not response.content:
                        return {}
                    try:
                        payload = response.json()
                    except ValueError as exc:
                        raise TMSContractError(
                            "TMS returned a successful response with invalid JSON"
                        ) from exc
                    if not isinstance(payload, dict):
                        raise TMSContractError(
                            "TMS returned a response that is not a JSON object"
                        )
                    return payload

                if attempt == max_attempts - 1:
                    if self.provider_name == "dellivery":
                        self._raise_normalized_error(response)
                    response.raise_for_status()
            except httpx.TransportError as exc:
                if attempt == max_attempts - 1:
                    if self.provider_name == "dellivery":
                        raise TMSUnavailableError() from exc
                    raise

            await asyncio.sleep(delay)

        raise RuntimeError("TMS request retries were exhausted")

    def _raise_normalized_error(self, response: httpx.Response) -> None:
        status_code = response.status_code
        if status_code in {401, 403}:
            raise TMSAuthenticationError()
        if status_code == 404:
            raise TMSNotFoundError()
        if status_code == 429:
            raise TMSRateLimitError(
                self._retry_after_seconds(response.headers.get("Retry-After"))
            )
        if status_code >= 500 or status_code == 408:
            raise TMSUnavailableError(status_code=status_code)
        raise TMSProviderError(
            "request_rejected",
            f"TMS rejected the request (HTTP {status_code})",
            status_code=status_code,
        )

    async def get_shipment(self, awb: str) -> dict:
        shipment = await self.request(
            "GET",
            f"/v1/shipments/{quote(awb, safe='')}",
        )
        if not isinstance(shipment.get("status"), str) or not shipment["status"]:
            raise TMSContractError(
                "TMS shipment response does not contain a status string"
            )
        return shipment

    async def get_timeline(self, awb: str) -> list:
        shipment = await self.get_shipment(awb)
        timeline = shipment.get("timeline")
        if not isinstance(timeline, list):
            raise TMSContractError(
                "TMS shipment response does not contain a timeline array"
            )
        return timeline

    async def check_pincode(self, pincode: str) -> dict:
        response = await self.request(
            "GET",
            f"/v1/pincodes/{quote(pincode, safe='')}",
        )
        serviceable = response.get("serviceable")
        if not isinstance(serviceable, bool):
            raise TMSContractError(
                "TMS pincode response does not contain a boolean serviceable field"
            )
        return {
            **response,
            "pincode": response.get("pincode", pincode),
            "valid_format": bool(re.fullmatch(r"[1-9][0-9]{5}", pincode)),
            "serviceable": serviceable,
            "simulated": self.provider_name == "mock",
        }

    async def list_ndr(
        self,
        page: int = 1,
        *,
        status: str = "open",
        per_page: int = 50,
        awb: str | None = None,
    ) -> dict:
        if status not in {"open", "closed"}:
            raise ValueError("NDR status must be 'open' or 'closed'")
        if page < 1:
            raise ValueError("NDR page must be positive")
        if not 1 <= per_page <= 50:
            raise ValueError("NDR per_page must be between 1 and 50")

        params: dict[str, str | int] = {
            "status": status,
            "page": page,
            "per_page": per_page,
        }
        if awb:
            params["awb"] = awb
        result = await self.request("GET", "/v1/ndr", params=params)
        if not isinstance(result.get("items"), list):
            raise TMSContractError("TMS NDR response does not contain an items array")
        if "next_page" not in result:
            raise TMSContractError("TMS NDR response does not contain next_page")
        next_page = result.get("next_page")
        if next_page is not None and (
            isinstance(next_page, bool)
            or not isinstance(next_page, (int, str))
            or not str(next_page).isdigit()
            or int(next_page) < 1
        ):
            raise TMSContractError("TMS NDR response contains an invalid next_page")
        return result

    async def iter_ndr(
        self,
        *,
        status: str = "open",
        per_page: int = 50,
        awb: str | None = None,
    ):
        page = 1
        while True:
            result = await self.list_ndr(
                page=page,
                status=status,
                per_page=per_page,
                awb=awb,
            )
            for shipment in result["items"]:
                yield shipment
            next_page = result["next_page"]
            if next_page is None:
                break
            page = int(next_page)

    async def register_webhook(self, url: str) -> dict:
        return await self.request(
            "POST",
            "/v1/webhooks",
            json={"url": url},
            idempotency_key=hashlib.sha256(url.encode("utf-8")).hexdigest(),
            parse_json=False,
        )

    async def create_sandbox_ndr(
        self,
        *,
        reason_code: str,
        language: str,
        customer_name: str,
        idempotency_key: str,
    ) -> dict:
        request = SandboxNDRPayload(
            reason_code=reason_code,
            language=language,
            customer_name=customer_name,
        )
        return await self.request(
            "POST",
            "/v1/sandbox/ndr",
            json=request.model_dump(),
            idempotency_key=idempotency_key,
        )

    async def execute_action(
        self,
        awb: str,
        action: str,
        payload: dict,
        idempotency_key: str,
    ) -> dict:
        from app.agents.validators import business_validator

        validation = business_validator.validate(action, payload)
        if not validation.valid:
            raise ValueError(
                "TMS action failed business validation: "
                + "; ".join(validation.errors or validation.missing_fields)
            )
        awb_path = f"/v1/shipments/{quote(awb, safe='')}"
        if action == "reschedule":
            path = f"{awb_path}/reattempt"
            body = ReattemptPayload(
                date=payload["delivery_date"],
                slot=payload["slot"],
                note=payload.get("note", "Customer-confirmed reattempt"),
            ).model_dump(mode="json")
        elif action == "update_address":
            path = f"{awb_path}/address"
            body = AddressUpdatePayload.model_validate(
                {
                    key: payload[key]
                    for key in ("line1", "landmark", "city", "pincode")
                }
            ).model_dump()
        elif action == "switch_prepaid":
            path = f"{awb_path}/payment-mode"
            body = PaymentModePayload().model_dump()
        elif action == "confirm_rto":
            path = f"{awb_path}/rto"
            body = RTOPayload(reason=payload["reason"]).model_dump()
        elif action == "opt_out":
            path = f"{awb_path}/opt-out"
            body = EmptyWritePayload().model_dump()
        else:
            raise ValueError("Unsupported action")

        response = await self.request(
            "POST",
            path,
            json=body,
            idempotency_key=idempotency_key,
        )
        return ActionResult.model_validate({"success": True, **response}).model_dump(
            exclude_none=True
        )

    # Provider-neutral typed operations. Legacy dict methods above remain for
    # existing application callers and scripts while new adapters implement
    # this stable semantic contract.
    async def fetch_shipment(self, awb: str) -> Shipment:
        return Shipment.model_validate(await self.get_shipment(awb))

    async def list_ndrs(self, query: NDRQuery) -> Page:
        raw = await self.list_ndr(
            page=query.page,
            status=query.status,
            per_page=min(query.page_size, 50),
            awb=query.awb,
        )
        return Page(
            items=[NDREvent.model_validate(item) for item in raw["items"]],
            page=query.page,
            page_size=min(query.page_size, 50),
            total=raw.get("total"),
            next_page=raw.get("next_page"),
        )

    async def get_delivery_attempts(self, awb: str) -> list[DeliveryAttempt]:
        timeline = await self.get_timeline(awb)
        return [
            DeliveryAttempt.model_validate(
                {"awb": awb, "attempt_number": index, **event}
            )
            for index, event in enumerate(timeline, start=1)
            if isinstance(event, dict)
        ]

    async def check_serviceability(self, pincode: str) -> Serviceability:
        return Serviceability.model_validate(await self.check_pincode(pincode))

    async def update_status(
        self, request: StatusUpdate, idempotency_key: str
    ) -> ActionResult:
        raise TMSUnsupportedOperation("update_status")

    async def reschedule_delivery(
        self, request: RescheduleRequest, idempotency_key: str
    ) -> ActionResult:
        result = await self.execute_action(
            request.awb,
            "reschedule",
            {
                "delivery_date": request.delivery_date.isoformat(),
                "slot": request.slot,
                "note": request.note,
            },
            idempotency_key,
        )
        return ActionResult.model_validate(result)

    async def change_address(
        self, request: AddressChange, idempotency_key: str
    ) -> ActionResult:
        result = await self.execute_action(
            request.awb,
            "update_address",
            request.model_dump(exclude={"awb"}),
            idempotency_key,
        )
        return ActionResult.model_validate(result)

    async def convert_to_prepaid(
        self, request: PrepaidConversion, idempotency_key: str
    ) -> ActionResult:
        if not request.customer_confirmed:
            raise ValueError("Prepaid conversion requires customer confirmation")
        result = await self.execute_action(
            request.awb, "switch_prepaid", {}, idempotency_key
        )
        return ActionResult.model_validate(result)

    async def confirm_rto(
        self, request: RTOConfirmation, idempotency_key: str
    ) -> ActionResult:
        result = await self.execute_action(
            request.awb,
            "confirm_rto",
            {"reason": request.reason},
            idempotency_key,
        )
        return ActionResult.model_validate(result)

    async def opt_out(self, awb: str, idempotency_key: str) -> ActionResult:
        result = await self.execute_action(awb, "opt_out", {}, idempotency_key)
        return ActionResult.model_validate(result)

    async def register_webhook_contract(
        self, request: WebhookRegistrationRequest
    ) -> WebhookRegistrationResult:
        await self.request(
            "POST",
            "/v1/webhooks",
            json={"url": request.url},
            idempotency_key=request.idempotency_key,
            parse_json=False,
        )
        return WebhookRegistrationResult(registered=True)

    async def verify_webhook(
        self, headers: dict[str, str], raw_body: bytes, verification_context: dict[str, str]
    ) -> WebhookVerification:
        # The existing local callback is authenticated by an opaque URL token.
        # This says nothing about an unknown provider's signature contract.
        expected = verification_context.get("registered_callback_token", "")
        presented = verification_context.get("callback_token", "")
        verified = bool(expected) and hmac.compare_digest(expected, presented)
        return WebhookVerification(
            verified=verified,
            mechanism="mock-callback-token",
            reason=None if verified else "callback_token_mismatch",
        )

    async def close(self):
        await self.client.aclose()


class DelliveryTMSAdapter(MockTMSAdapter):
    def __init__(self, api_key: str | None = None):
        super().__init__(api_key=api_key, provider_name="dellivery")


class TMSClient:
    """Backwards-compatible façade over the configured provider adapter."""

    def __init__(self, api_key: str | None = None, *, _bearer_auth: bool = True):
        from app.integrations.tms_registry import create_tms_adapter

        self._adapter = create_tms_adapter(
            api_key=api_key,
            bearer_auth=_bearer_auth,
        )

    def __getattr__(self, name: str):
        return getattr(self._adapter, name)

    @classmethod
    async def create_sandbox_tenant(
        cls, name: str, idempotency_key: str
    ) -> SandboxTenantProvisionResponse:
        provisioning_key = (
            settings.dellivery_tms_provisioning_api_key.get_secret_value()
        )
        if not provisioning_key.strip():
            raise ValueError("Dellivery TMS provisioning credential is not configured")
        client = cls(api_key=provisioning_key)
        try:
            method = getattr(client._adapter, "create_sandbox_tenant", None)
            if method is None:
                raise TMSUnsupportedOperation("create_sandbox_tenant")
            return await method(name, idempotency_key)
        finally:
            await client.close()

    async def get_shipment(self, awb: str) -> dict:
        method = getattr(self._adapter, "get_shipment", None)
        if method is not None:
            return await method(awb)
        return (await self._adapter.fetch_shipment(awb)).model_dump()

    async def get_timeline(self, awb: str) -> list:
        method = getattr(self._adapter, "get_timeline", None)
        if method is not None:
            return await method(awb)
        return [item.model_dump() for item in await self._adapter.get_delivery_attempts(awb)]

    async def list_ndr(
        self, page: int = 1, *, status: str = "open", per_page: int = 50,
        awb: str | None = None,
    ) -> dict:
        method = getattr(self._adapter, "list_ndr", None)
        if method is not None:
            return await method(page=page, status=status, per_page=per_page, awb=awb)
        result = await self._adapter.list_ndrs(
            NDRQuery(status=status, page=page, page_size=per_page, awb=awb)
        )
        return result.model_dump()

    async def check_pincode(self, pincode: str) -> dict:
        method = getattr(self._adapter, "check_pincode", None)
        if method is not None:
            return await method(pincode)
        return (await self._adapter.check_serviceability(pincode)).model_dump()

    async def execute_action(
        self, awb: str, action: str, payload: dict, idempotency_key: str
    ) -> dict:
        method = getattr(self._adapter, "execute_action", None)
        if method is not None:
            return await method(awb, action, payload, idempotency_key)
        if action == "reschedule":
            request = RescheduleRequest(
                awb=awb, delivery_date=payload["delivery_date"],
                slot=payload["slot"], note=payload.get("note"),
            )
            result = await self._adapter.reschedule_delivery(request, idempotency_key)
        elif action == "update_address":
            result = await self._adapter.change_address(
                AddressChange(awb=awb, **payload), idempotency_key
            )
        elif action == "switch_prepaid":
            result = await self._adapter.convert_to_prepaid(
                PrepaidConversion(awb=awb, customer_confirmed=True), idempotency_key
            )
        elif action == "confirm_rto":
            result = await self._adapter.confirm_rto(
                RTOConfirmation(awb=awb, reason=payload["reason"]), idempotency_key
            )
        elif action == "opt_out":
            result = await self._adapter.opt_out(awb, idempotency_key)
        else:
            raise ValueError("Unsupported action")
        return result.model_dump()

    async def register_webhook(self, url: str) -> dict:
        method = getattr(self._adapter, "register_webhook", None)
        if method is not None:
            return await method(url)
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()
        result = await self._adapter.register_webhook_contract(
            WebhookRegistrationRequest(url=url, idempotency_key=key)
        )
        return result.model_dump()

    async def request(self, *args, **kwargs) -> dict:
        method = getattr(self._adapter, "request", None)
        if method is None:
            raise TMSUnsupportedOperation("raw_provider_request")
        return await method(*args, **kwargs)

    async def create_sandbox_ndr(self, **kwargs) -> dict:
        method = getattr(self._adapter, "create_sandbox_ndr", None)
        if method is None:
            raise TMSUnsupportedOperation("create_sandbox_ndr")
        return await method(**kwargs)

    async def close(self) -> None:
        await self._adapter.close()
