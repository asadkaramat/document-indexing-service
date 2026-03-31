import json
import logging
import redis.asyncio as aioredis
from worker.config import settings
from worker.processor import process

logger = logging.getLogger(__name__)

_redis: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = await aioredis.from_url(settings.redis_url, decode_responses=True)
    return _redis


async def run():
    logger.info("Indexing worker started, waiting for jobs...")
    r = await get_redis()
    while True:
        try:
            result = await r.blpop(settings.redis_queue_name, timeout=0)
            if result is None:
                continue
            _, raw_job = result
            job = json.loads(raw_job)
            try:
                await process(job)
            except Exception as e:
                logger.error(f"Failed to process job {job}: {e}", exc_info=True)
        except Exception as e:
            logger.error(f"Consumer error: {e}", exc_info=True)
