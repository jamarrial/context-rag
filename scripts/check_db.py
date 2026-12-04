import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.settings import settings


async def main() -> None:
    engine = create_async_engine(settings.database_url)
    async with engine.connect() as conn:
        version = await conn.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
        distance = await conn.scalar(
            text("SELECT CAST('[1,2,3]' AS vector) <=> CAST('[3,1,2]' AS vector)")
        )
    await engine.dispose()
    print(f"pgvector {version}, cosine distance {distance:.4f}")


asyncio.run(main())
