import pytest
from sqlalchemy.engine import make_url

from scripts.seed_demo import _validate_target


def _neon_url():
    return make_url("postgresql+asyncpg://ep-demo-test.neon.tech/dellivery")


def test_remote_seed_requires_explicit_target_metadata():
    with pytest.raises(ValueError, match="requires --expected-host"):
        _validate_target(
            _neon_url(),
            use_unpooled=True,
            expected_host=None,
            expected_database=None,
            expected_tenant_prefix=None,
            tenant_id="a" * 64,
        )


def test_remote_seed_rejects_an_unexpected_host_or_tenant():
    with pytest.raises(ValueError, match="host does not match"):
        _validate_target(
            _neon_url(),
            use_unpooled=True,
            expected_host="ep-other.neon.tech",
            expected_database="dellivery",
            expected_tenant_prefix="a" * 12,
            tenant_id="a" * 64,
        )

    with pytest.raises(ValueError, match="tenant does not match"):
        _validate_target(
            _neon_url(),
            use_unpooled=True,
            expected_host="ep-demo-test.neon.tech",
            expected_database="dellivery",
            expected_tenant_prefix="b" * 12,
            tenant_id="a" * 64,
        )


def test_remote_seed_accepts_only_the_exact_direct_target():
    _validate_target(
        _neon_url(),
        use_unpooled=True,
        expected_host="ep-demo-test.neon.tech",
        expected_database="dellivery",
        expected_tenant_prefix="a" * 12,
        tenant_id="a" * 64,
    )


def test_remote_seed_requires_unpooled_connection():
    with pytest.raises(ValueError, match="requires --use-unpooled"):
        _validate_target(
            _neon_url(),
            use_unpooled=False,
            expected_host="ep-demo-test.neon.tech",
            expected_database="dellivery",
            expected_tenant_prefix="a" * 12,
            tenant_id="a" * 64,
        )
