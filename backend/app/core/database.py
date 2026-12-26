import ssl

from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


def database_url_options(database_url: str) -> tuple[URL, dict[str, object]]:
    url = make_url(database_url)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+asyncpg")

    if url.host and url.host.endswith(".neon.tech"):
        query = {
            key: value
            for key, value in url.query.items()
            if key not in {"channel_binding", "sslmode"}
        }
        return (
            url.set(drivername="postgresql+asyncpg", query=query),
            {"ssl": ssl.create_default_context()},
        )
    return url, {}


database_url, database_connect_args = database_url_options(settings.database_url)
engine = create_async_engine(
    database_url,
    connect_args=database_connect_args,
    echo=settings.debug,
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
