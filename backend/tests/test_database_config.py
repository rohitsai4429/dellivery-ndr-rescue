from app.core.config import Settings
from app.core.database import database_url_options


def test_migration_database_url_defaults_to_runtime_url():
    settings = Settings(
        database_url="postgresql+asyncpg://runtime",
        tms_base_url="https://tms.example.test",
        _env_file=None,
    )

    assert settings.migration_database_url == settings.database_url


def test_migration_database_url_prefers_unpooled_url():
    settings = Settings(
        database_url="postgresql+asyncpg://pooled",
        database_url_unpooled="postgresql+asyncpg://direct",
        tms_base_url="https://tms.example.test",
        _env_file=None,
    )

    assert settings.migration_database_url == settings.database_url_unpooled


def test_neon_url_uses_asyncpg_and_verifies_tls():
    url, connect_args = database_url_options(
        "postgresql://user:password@ep-example-pooler.ap-southeast-1.aws.neon.tech/"
        "dellivery?channel_binding=require&sslmode=require"
    )

    assert url.drivername == "postgresql+asyncpg"
    assert url.query == {}
    assert connect_args["ssl"].check_hostname is True
    assert connect_args["ssl"].verify_mode.name == "CERT_REQUIRED"


def test_non_neon_database_url_is_unchanged():
    url, connect_args = database_url_options(
        "postgresql+asyncpg://user:password@127.0.0.1:5432/dellivery"
    )

    assert url.drivername == "postgresql+asyncpg"
    assert url.host == "127.0.0.1"
    assert connect_args == {}


def test_render_postgres_url_uses_asyncpg():
    url, connect_args = database_url_options(
        "postgresql://user:password@dpg-example.render.com:5432/dellivery"
    )

    assert url.drivername == "postgresql+asyncpg"
    assert url.host == "dpg-example.render.com"
    assert connect_args == {}
