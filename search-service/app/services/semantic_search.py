from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue
from app.config import settings

_client: QdrantClient | None = None


def get_client() -> QdrantClient:
    global _client
    if _client is None:
        _client = QdrantClient(url=settings.qdrant_url)
    return _client


def collection_name(tenant_id: str) -> str:
    return f"tenant_{tenant_id.replace('-', '_')}"


async def search(tenant_id: str, query_vector: list[float], limit: int) -> list[dict]:
    client = get_client()
    name = collection_name(tenant_id)
    try:
        collections = [c.name for c in client.get_collections().collections]
        if name not in collections:
            return []
        results = client.search(
            collection_name=name,
            query_vector=query_vector,
            limit=limit,
            with_payload=True,
            score_threshold=0.4,
        )
        return [
            {
                "document_id": r.payload["document_id"],
                "chunk_text": r.payload["chunk_text"],
                "score": r.score,
                "chunk_index": r.payload.get("chunk_index", 0),
            }
            for r in results
        ]
    except Exception:
        return []
