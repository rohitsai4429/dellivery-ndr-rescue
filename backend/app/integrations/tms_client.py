import asyncio
import hashlib
import random
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.integrations.rate_limiter import RateLimiter

_limiters: dict[tuple[str, str], RateLimiter] = {}


class TMSContractError(RuntimeError):
    pass


class TMSClient:
    def __init__(self, api_key: str | None = None, *, _bearer_auth: bool = True):
        resolved_api_key = settings.tms_api_key if api_key is None else api_key
        if not resolved_api_key or not resolved_api_key.strip():
            raise ValueError("A non-empty TMS API key is required")
        self.api_key = resolved_api_key.strip()

        configured_base_url = (
            settings.tms_mock_url if settings.tms_use_mock else settings.tms_base_url
        ).rstrip("/")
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
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=settings.tms_timeout_seconds,
            headers=headers,
        )

    @classmethod
    async def create_sandbox_tenant(
        cls,
        name: str,
        idempotency_key: str | None = None,
    ) -> dict:
        bootstrap_client = cls(
            api_key="sandbox-tenant-bootstrap",
            _bearer_auth=False,
        )
        try:
            return await bootstrap_client.request(
                "POST",
                "/v1/sandbox/tenants",
                json={"name": name},
                idempotency_key=idempotency_key
                or hashlib.sha256(name.encode("utf-8")).hexdigest(),
            )
        finally:
            await bootstrap_client.close()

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
        if method == "POST" and not idempotency_key:
            raise ValueError("Write requests require an idempotency key")

        headers = dict(kwargs.pop("headers", {}))
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        max_attempts = settings.tms_max_retries + 1
        for attempt in range(max_attempts):
            await self.limiter.acquire()
            delay = min(2**attempt, 30) + random.uniform(0, 0.5)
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
                        delay = max(delay, retry_after)
                elif response.status_code < 500:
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
                    response.raise_for_status()
            except httpx.TransportError:
                if attempt == max_attempts - 1:
                    raise

            await asyncio.sleep(delay)

        raise RuntimeError("TMS request retries were exhausted")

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
            "simulated": settings.tms_use_mock,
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
        return await self.request(
            "POST",
            "/v1/sandbox/ndr",
            json={
                "reason_code": reason_code,
                "language": language,
                "customer_name": customer_name,
            },
            idempotency_key=idempotency_key,
        )

    async def execute_action(
        self,
        awb: str,
        action: str,
        payload: dict,
        idempotency_key: str,
    ) -> dict:
        awb_path = f"/v1/shipments/{quote(awb, safe='')}"
        if action == "reschedule":
            path = f"{awb_path}/reattempt"
            body = {
                "date": payload["delivery_date"],
                "slot": payload["slot"],
                "note": payload.get("note", "Customer-confirmed reattempt"),
            }
        elif action == "update_address":
            path = f"{awb_path}/address"
            body = {
                key: payload[key]
                for key in ("line1", "landmark", "city", "pincode")
            }
        elif action == "switch_prepaid":
            path = f"{awb_path}/payment-mode"
            body = {"mode": "prepaid"}
        elif action == "confirm_rto":
            path = f"{awb_path}/rto"
            body = {"reason": payload["reason"]}
        elif action == "opt_out":
            path = f"{awb_path}/opt-out"
            body = {}
        else:
            raise ValueError("Unsupported action")

        response = await self.request(
            "POST",
            path,
            json=body,
            idempotency_key=idempotency_key,
            parse_json=False,
        )
        return {"success": True, **response}

    async def close(self):
        await self.client.aclose()
