from cryptography.fernet import Fernet
import asyncpg


async def generate_and_store_tenant_key(pool: asyncpg.Pool, tenant_id: str) -> str:
    key = Fernet.generate_key().decode()
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO encryption_keys (tenant_id, fernet_key) VALUES ($1::uuid, $2)",
            tenant_id, key
        )
    return key


async def get_tenant_key(pool: asyncpg.Pool, tenant_id: str) -> str | None:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT fernet_key FROM encryption_keys WHERE tenant_id = $1::uuid",
            tenant_id
        )
    return row["fernet_key"] if row else None
