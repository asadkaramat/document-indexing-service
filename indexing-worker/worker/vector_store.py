import uuid
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct,
    Filter, FieldCondition, MatchValue
)
from worker.config import settings

VECTOR_SIZE = 384  # all-MiniLM-L6-v2 output dimension

_client: QdrantClient | None = None


def get_client() -> QdrantClient:
    global _client
    if _client is None:
        _client = QdrantClient(url=settings.qdrant_url)
    return _client


def collection_name(tenant_id: str) -> str:
    return f"tenant_{tenant_id.replace('-', '_')}"


def ensure_collection(tenant_id: str):
    client = get_client()
    name = collection_name(tenant_id)
    existing = [c.name for c in client.get_collections().collections]
    if name not in existing:
        client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )


def delete_document_points(tenant_id: str, document_id: str):
    client = get_client()
    client.delete(
        collection_name=collection_name(tenant_id),
        points_selector=Filter(
            must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))]
        ),
    )


def upsert_chunks(
    tenant_id: str,
    document_id: str,
    chunks: list[str],
    embeddings: list[list[float]],
):
    client = get_client()
    name = collection_name(tenant_id)
    points = [
        PointStruct(
            id=str(uuid.uuid4()),
            vector=embedding,
            payload={
                "document_id": document_id,
                "tenant_id": tenant_id,
                "chunk_text": chunk,
                "chunk_index": i,
            },
        )
        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings))
    ]
    if points:
        client.upsert(collection_name=name, points=points)
