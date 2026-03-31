from opensearchpy import OpenSearch
from app.config import settings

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


async def search(tenant_id: str, query: str, limit: int) -> list[dict]:
    client = get_client()
    name = index_name(tenant_id)
    try:
        if not client.indices.exists(index=name):
            return []
        response = client.search(
            index=name,
            body={
                "query": {
                    "match": {
                        "chunk_text": {
                            "query": query,
                            "analyzer": "english",
                        }
                    }
                },
                "_source": ["document_id", "chunk_text", "chunk_index"],
                "size": limit,
            },
        )
        return [
            {
                "document_id": hit["_source"]["document_id"],
                "chunk_text": hit["_source"]["chunk_text"],
                "score": hit["_score"],
                "chunk_index": hit["_source"].get("chunk_index", 0),
            }
            for hit in response["hits"]["hits"]
        ]
    except Exception:
        return []
