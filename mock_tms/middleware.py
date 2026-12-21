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

        self.rate_limit = 30
        self.window_seconds = 60

        self.failure_rate = float(
            os.getenv("MOCK_FAILURE_RATE", "0.10")
        )

        self.lost_response_rate = float(
            os.getenv("MOCK_LOST_RESPONSE_RATE", "0.10")
        )

    async def dispatch(self, request, call_next):

        if not request.url.path.startswith("/v1/"):
            return await call_next(request)

        api_key = request.headers.get(
            "X-API-Key", "local-development"
        )

        now = time.monotonic()

        with self.lock:
            history = self.requests[api_key]

            while history and now - history[0] >= self.window_seconds:
                history.popleft()

            if len(history) >= self.rate_limit:
                retry_after = max(
                    1, int(self.window_seconds - (now - history[0])) + 1
                )

                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded"},
                    headers={"Retry-After": str(retry_after)},
                )

            history.append(now)

        # Simulate failure before processing.
        if random.random() < self.failure_rate:
            return JSONResponse(
                status_code=500,
                content={"detail": "Simulated TMS failure"},
            )

        response = await call_next(request)

        # Simulate a successful write with an unavailable response.
        if (
            request.method == "POST"
            and 200 <= response.status_code < 300
            and random.random() < self.lost_response_rate
        ):
            return JSONResponse(
                status_code=504,
                content={"detail": "Simulated response timeout"},
            )

        return response