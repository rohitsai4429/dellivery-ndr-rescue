import os
import random
import time
from collections import defaultdict, deque
from threading import Lock

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class TMSMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)

        self.requests = defaultdict(deque)
        self.lock = Lock()

        self.rate_limit = int(os.getenv("MOCK_RATE_LIMIT", "30"))
        self.window_seconds = int(os.getenv("MOCK_RATE_WINDOW_SECONDS", "60"))

        self.failure_rate = float(os.getenv("MOCK_FAILURE_RATE", "0.0"))
        self.lost_response_rate = float(os.getenv("MOCK_LOST_RESPONSE_RATE", "0.0"))

    async def dispatch(self, request, call_next):
        if not request.url.path.startswith("/v1/"):
            return await call_next(request)

        tenant_creation = (
            request.method == "POST"
            and request.url.path == "/v1/sandbox/tenants"
        )
        authorization = request.headers.get("Authorization", "")
        scheme, _, api_key = authorization.partition(" ")
        if tenant_creation:
            api_key = request.client.host if request.client else "unknown"
        elif scheme.lower() != "bearer" or not api_key.strip():
            return JSONResponse(
                status_code=401,
                content={"detail": "Authorization: Bearer <key> is required"},
            )
        else:
            api_key = api_key.strip()

        if request.method == "POST" and not request.headers.get("Idempotency-Key"):
            return JSONResponse(
                status_code=400,
                content={"detail": "Idempotency-Key header is required"},
            )

        deterministic = request.headers.get("X-Mock-Failure")

        if deterministic == "429":
            return JSONResponse(
                status_code=429,
                content={"detail": "Simulated rate limit exceeded"},
                headers={"Retry-After": "1"},
            )

        now = time.monotonic()
        with self.lock:
            history = self.requests[api_key]
            while history and now - history[0] >= self.window_seconds:
                history.popleft()

            if len(history) >= self.rate_limit:
                retry_after = max(1, int(self.window_seconds - (now - history[0])) + 1)
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded"},
                    headers={"Retry-After": str(retry_after)},
                )
            history.append(now)

        # Deterministic failure injection via header (for automated tests).
        if deterministic == "500" or (
            deterministic is None and random.random() < self.failure_rate
        ):
            return JSONResponse(
                status_code=500,
                content={"detail": "Simulated TMS failure"},
            )
        if deterministic == "504":
            return JSONResponse(
                status_code=504,
                content={"detail": "Simulated gateway timeout"},
            )

        response = await call_next(request)

        # Simulate a successful write whose response is lost in transit.
        if (
            request.method == "POST"
            and 200 <= response.status_code < 300
            and (
                deterministic == "lost_response"
                or (
                    deterministic is None
                    and random.random() < self.lost_response_rate
                )
            )
        ):
            return JSONResponse(
                status_code=504,
                content={"detail": "Simulated response timeout"},
            )

        return response
