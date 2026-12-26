import hashlib
import hmac
import math

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings


class LoginRateLimiter:
    """PostgreSQL-backed sliding-window limiter shared by backend processes.

    Callers must keep check(), record_failure()/clear() in one transaction.
    check() takes a transaction-scoped advisory lock for the hashed key so
    simultaneous login requests cannot pass the threshold check together.
    """

    def __init__(self, max_attempts: int = 10, window_seconds: float = 60.0):
        if max_attempts < 1 or window_seconds <= 0:
            raise ValueError("Rate limit and window must be positive")
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds

    @staticmethod
    def key_digest(key: str) -> str:
        secret = settings.session_secret or settings.tenant_fingerprint_key
        if secret:
            return hmac.new(
                secret.encode("utf-8"), key.encode("utf-8"), hashlib.sha256
            ).hexdigest()
        return hashlib.sha256(key.encode("utf-8")).hexdigest()

    async def check(self, session: AsyncSession, key: str) -> tuple[bool, int]:
        key_hash = self.key_digest(key)
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key_hash, 0))"),
            {"key_hash": key_hash},
        )
        await session.execute(
            text(
                "DELETE FROM login_rate_limit_attempts "
                "WHERE attempted_at <= clock_timestamp() "
                "- make_interval(secs => :window_seconds)"
            ),
            {"window_seconds": self.window_seconds},
        )
        row = (
            await session.execute(
                text(
                    "SELECT count(*) AS attempt_count, min(attempted_at) AS oldest, "
                    "clock_timestamp() AS checked_at "
                    "FROM login_rate_limit_attempts WHERE key_hash = :key_hash"
                ),
                {"key_hash": key_hash},
            )
        ).one()
        if row.attempt_count < self.max_attempts:
            return True, 0
        remaining = self.window_seconds - (row.checked_at - row.oldest).total_seconds()
        return False, max(1, math.ceil(remaining))

    async def record_failure(self, session: AsyncSession, key: str) -> None:
        await session.execute(
            text(
                "INSERT INTO login_rate_limit_attempts (key_hash, attempted_at) "
                "VALUES (:key_hash, clock_timestamp())"
            ),
            {"key_hash": self.key_digest(key)},
        )

    async def clear(self, session: AsyncSession, key: str) -> None:
        await session.execute(
            text("DELETE FROM login_rate_limit_attempts WHERE key_hash = :key_hash"),
            {"key_hash": self.key_digest(key)},
        )


login_rate_limiter = LoginRateLimiter(max_attempts=10, window_seconds=60.0)
