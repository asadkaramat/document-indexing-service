import uuid
from opensearchpy import OpenSearch
from worker.config import settings

VECTOR_SIZE = 384  # all-MiniLM-L6-v2 output dimension

_client: OpenSearch | None = None


def get_client() -> OpenSearch:
    global _client
    if _client is None:
        _client = OpenSearch(
            hosts=[settings.opensearch_url],
            use_ssl=False,
            verify_certs=False,
            http_compress=True,
        )
    return _client


def index_name(tenant_id: str) -> str:
    return f"documents_{tenant_id.replace('-', '_')}"


def ensure_index(tenant_id: str):
    client = get_client()
    name = index_name(tenant_id)
    if not client.indices.exists(index=name):
        client.indices.create(
            index=name,
            body={
                "settings": {
                    "index": {
                        "knn": True,
                        "number_of_shards": 1,
                        "number_of_replicas": 0,
                    }
                },
                "mappings": {
                    "properties": {
                        "document_id": {"type": "keyword"},
                        "chunk_text": {"type": "text", "analyzer": "english"},
                        "chunk_index": {"type": "integer"},
                        "embedding": {
                            "type": "knn_vector",
                            "dimension": VECTOR_SIZE,
                            "method": {
                                "name": "hnsw",
                                "space_type": "cosinesimil",
                                "engine": "lucene",
                            },
                        },
                    }
                },
            },
        )


def delete_document_chunks(tenant_id: str, document_id: str):
    client = get_client()
    client.delete_by_query(
        index=index_name(tenant_id),
        body={"query": {"term": {"document_id": document_id}}},
        refresh=True,
    )


def upsert_chunks(
    tenant_id: str,
    document_id: str,
    chunks: list[str],
    embeddings: list[list[float]],
):
    client = get_client()
    name = index_name(tenant_id)
    actions = []
    for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
        actions.append({"index": {"_index": name, "_id": str(uuid.uuid4())}})
        actions.append({
            "document_id": document_id,
            "chunk_text": chunk,
            "chunk_index": i,
            "embedding": embedding,
        })
    if actions:
        client.bulk(body=actions, refresh=True)
