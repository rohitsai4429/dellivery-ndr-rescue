"""Regression tests for login rate limiting / brute-force protection."""
from app.core.login_limiter import LoginRateLimiter


def test_login_rate_limiter_blocks_after_threshold():
    limiter = LoginRateLimiter(max_attempts=3, window_seconds=60.0)
    key = "admin:127.0.0.1"

    for _ in range(3):
        allowed, _ = limiter.check(key)
        assert allowed is True
        limiter.record_failure(key)

    allowed, retry_after = limiter.check(key)
    assert allowed is False
    assert retry_after >= 1


def test_login_rate_limiter_clears_on_success():
    limiter = LoginRateLimiter(max_attempts=2, window_seconds=60.0)
    key = "customer:127.0.0.1:user@example.com"

    limiter.record_failure(key)
    limiter.record_failure(key)
    assert limiter.check(key)[0] is False

    limiter.clear(key)
    assert limiter.check(key)[0] is True
