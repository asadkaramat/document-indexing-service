import json
import redis.asyncio as aioredis
from app.config import settings

_redis: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = await aioredis.from_url(settings.redis_url, decode_responses=True)
    return _redis


async def push_indexing_job(tenant_id: str, document_id: str, minio_path: str):
    r = await get_redis()
    job = json.dumps({
        "tenant_id": tenant_id,
        "document_id": document_id,
        "minio_path": minio_path,
    })
    await r.rpush(settings.redis_queue_name, job)
