from app.database import get_pool


async def search(tenant_id: str, query: str, limit: int) -> list[dict]:
    pool = await get_pool()
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT
                    dc.document_id::text,
                    dc.chunk_text,
                    dc.chunk_index,
                    ts_rank(dc.chunk_tsvector, plainto_tsquery('english', $1)) AS score
                FROM document_chunks dc
                WHERE dc.tenant_id = $2::uuid
                  AND dc.chunk_tsvector @@ plainto_tsquery('english', $1)
                ORDER BY score DESC
                LIMIT $3
                """,
                query, tenant_id, limit
            )
        return [
            {
                "document_id": str(row["document_id"]),
                "chunk_text": row["chunk_text"],
                "score": float(row["score"]),
                "chunk_index": row["chunk_index"],
            }
            for row in rows
        ]
    except Exception:
        return []
