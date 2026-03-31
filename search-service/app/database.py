import asyncio
import asyncpg
from app.config import settings

_pool: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        for attempt in range(10):
            try:
                _pool = await asyncpg.create_pool(settings.postgres_url, min_size=2, max_size=10)
                return _pool
            except Exception as e:
                if attempt == 9:
                    raise
                wait = 2 ** attempt
                print(f"DB connection failed (attempt {attempt+1}/10), retrying in {wait}s: {e}")
                await asyncio.sleep(wait)
    return _pool


async def close_pool():
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
