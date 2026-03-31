import asyncio
import time
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.dependencies import get_current_user
from app.database import get_pool
from app.services import embedder, semantic_search, keyword_search, fusion

router = APIRouter(prefix="/search", tags=["search"])


class SearchRequest(BaseModel):
    query: str
    limit: int = 10


@router.post("")
async def search(body: SearchRequest, current_user: dict = Depends(get_current_user)):
    start = time.time()
    tenant_id = current_user["tenant_id"]

    query_vector = embedder.embed_query(body.query)

    semantic_task = asyncio.create_task(
        semantic_search.search(tenant_id, query_vector, body.limit * 2)
    )
    keyword_task = asyncio.create_task(
        keyword_search.search(tenant_id, body.query, body.limit * 2)
    )
    sem_results, kw_results = await asyncio.gather(semantic_task, keyword_task)

    fused = fusion.reciprocal_rank_fusion(sem_results, kw_results)[: body.limit]

    # Enrich with filenames
    if fused:
        pool = await get_pool()
        doc_ids = list({r["document_id"] for r in fused})
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT id::text, filename FROM documents WHERE id = ANY($1::uuid[]) AND tenant_id = $2::uuid",
                doc_ids, tenant_id
            )
        filename_map = {str(r["id"]): r["filename"] for r in rows}
        for item in fused:
            item["filename"] = filename_map.get(item["document_id"], "unknown")

    took_ms = int((time.time() - start) * 1000)

    return {
        "results": fused,
        "query": body.query,
        "took_ms": took_ms,
    }
