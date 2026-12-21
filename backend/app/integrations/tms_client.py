import asyncio
import hashlib
import random

import httpx

from app.core.config import settings
from app.integrations.rate_limiter import RateLimiter


_limiters = {}


class TMSClient:
    def __init__(self, api_key: str | None = None):
        self.api_key = (
            api_key
            or settings.tms_api_key
            or "local-development"
        )

        self.base_url = (
            settings.tms_mock_url
            if settings.tms_use_mock
            else settings.tms_base_url
        ).rstrip("/")

        limiter_key = (
            self.base_url,
            hashlib.sha256(self.api_key.encode()).hexdigest(),
        )

        self.limiter = _limiters.setdefault(
            limiter_key,
            RateLimiter(settings.tms_rate_limit),
        )

        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=settings.tms_timeout_seconds,
            headers={"X-API-Key": self.api_key},
        )

    async def request(
        self,
        method: str,
        path: str,
        *,
        idempotency_key: str | None = None,
        **kwargs,
    ):
        method = method.upper()

        if method == "POST" and not idempotency_key:
            raise ValueError("Write requests require an idempotency key")

        headers = dict(kwargs.pop("headers", {}))

        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        max_attempts = settings.tms_max_retries + 1

        for attempt in range(max_attempts):
            await self.limiter.acquire()

            delay = min(2 ** attempt, 30) + random.uniform(0, 0.5)

            try:
                response = await self.client.request(
                    method,
                    path,
                    headers=headers,
                    **kwargs,
                )

                if response.status_code == 429:
                    retry_after = response.headers.get(
                        "Retry-After", ""
                    )
                    try:
                        delay = max(delay, float(retry_after))
                    except ValueError:
                        pass

                elif response.status_code < 500:
                    response.raise_for_status()
                    return response.json()

                if attempt == max_attempts - 1:
                    response.raise_for_status()

            except httpx.TransportError:
                if attempt == max_attempts - 1:
                    raise

            await asyncio.sleep(delay)

    async def get_shipment(self, awb: str):
        return await self.request(
            "GET",
            f"/v1/shipments/{awb}",
        )

    async def list_ndr(self, page: int = 1):
        return await self.request(
            "GET",
            "/v1/ndr",
            params={"page": page, "limit": 50},
        )

    async def iter_ndr(self):
        page = 1

        while True:
            result = await self.list_ndr(page)

            for shipment in result["items"]:
                yield shipment

            if not result["has_more"]:
                break

            page += 1

    async def execute_action(
        self,
        awb: str,
        action: str,
        payload: dict,
        idempotency_key: str,
    ):
        endpoints = {
            "reschedule": "reschedule",
            "update_address": "address",
            "confirm_rto": "rto",
            "switch_prepaid": "prepaid",
            "opt_out": "opt-out",
        }

        if action not in endpoints:
            raise ValueError("Unsupported action")

        return await self.request(
            "POST",
            f"/v1/shipments/{awb}/{endpoints[action]}",
            json=payload,
            idempotency_key=idempotency_key,
        )

    async def close(self):
        await self.client.aclose()