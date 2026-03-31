import asyncpg
import json
from typing import Optional


async def write_audit_log(
    pool: asyncpg.Pool,
    tenant_id: str,
    action: str,
    resource_type: str,
    user_id: Optional[str] = None,
    resource_id: Optional[str] = None,
    metadata: Optional[dict] = None,
):
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO audit_logs (tenant_id, user_id, action, resource_type, resource_id, metadata)
            VALUES ($1::uuid, $2::uuid, $3, $4, $5, $6::jsonb)
            """,
            tenant_id,
            user_id,
            action,
            resource_type,
            resource_id,
            json.dumps(metadata) if metadata else None,
        )
