"""Unit tests for PostgreSQL-shared login rate limit key handling."""
import pytest

from app.core.login_limiter import LoginRateLimiter


def test_login_rate_limit_key_is_stably_hashed():
    key = "customer:127.0.0.1:user@example.com"
    first = LoginRateLimiter.key_digest(key)

    assert first == LoginRateLimiter.key_digest(key)
    assert len(first) == 64
    assert key not in first


@pytest.mark.parametrize(("maximum", "window"), [(0, 60), (10, 0), (10, -1)])
def test_login_rate_limiter_rejects_invalid_configuration(maximum, window):
    with pytest.raises(ValueError):
        LoginRateLimiter(max_attempts=maximum, window_seconds=window)
