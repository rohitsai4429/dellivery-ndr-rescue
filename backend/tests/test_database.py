import pytest
from sqlalchemy import text

from app.core.database import engine

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_database_connection():
    try:
        async with engine.connect() as connection:
            result = await connection.execute(text("SELECT 1"))
            assert result.scalar_one() == 1
    finally:
        await engine.dispose()
