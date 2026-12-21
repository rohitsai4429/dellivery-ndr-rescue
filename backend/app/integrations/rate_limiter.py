import asyncio
import time
from collections import deque


class RateLimiter:
    def __init__(self, limit: int = 30, window: int = 60):
        self.limit = limit
        self.window = window
        self.requests = deque()
        self.lock = asyncio.Lock()

    async def acquire(self):
        while True:
            async with self.lock:
                now = time.monotonic()

                while (
                    self.requests
                    and now - self.requests[0] >= self.window
                ):
                    self.requests.popleft()

                if len(self.requests) < self.limit:
                    self.requests.append(now)
                    return

                wait_time = self.window - (
                    now - self.requests[0]
                )

            await asyncio.sleep(max(wait_time, 0.01))