import asyncio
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


def _index_name(tenant_id: str) -> str:
    return f"documents_{tenant_id.replace('-', '_')}"


async def delete_document_chunks(tenant_id: str, document_id: str):
    def _delete():
        client = get_client()
        name = _index_name(tenant_id)
        if client.indices.exists(index=name):
            client.delete_by_query(
                index=name,
                body={"query": {"term": {"document_id": document_id}}},
            )
    await asyncio.to_thread(_delete)
