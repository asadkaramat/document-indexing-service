import uuid
import logging
import io
import asyncio
from minio import Minio
from worker.config import settings
from worker.database import get_pool
from worker.encryption import decrypt
from worker.extractor import extract_text, chunk_text
from worker import embedder, vector_store

logger = logging.getLogger(__name__)

_minio: Minio | None = None


def get_minio() -> Minio:
    global _minio
    if _minio is None:
        _minio = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=False,
        )
    return _minio


async def process(job: dict):
    tenant_id = job["tenant_id"]
    document_id = job["document_id"]
    minio_path = job["minio_path"]
    filename = minio_path.split("/")[-1]

    logger.info(f"Processing document {document_id} for tenant {tenant_id}")

    pool = await get_pool()

    # 1. Fetch tenant encryption key
    async with pool.acquire() as conn:
        key_row = await conn.fetchrow(
            "SELECT fernet_key FROM encryption_keys WHERE tenant_id = $1::uuid",
            tenant_id
        )
    if not key_row:
        raise ValueError(f"No encryption key found for tenant {tenant_id}")

    fernet_key = key_row["fernet_key"]

    # 2. Download encrypted file from MinIO
    client = get_minio()
    def _download():
        response = client.get_object(settings.minio_bucket, minio_path)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()
    encrypted_bytes = await asyncio.to_thread(_download)

    # 3. Decrypt
    file_bytes = decrypt(encrypted_bytes, fernet_key)

    # 4. Extract text
    text = extract_text(file_bytes, filename)
    if not text.strip():
        logger.warning(f"Document {document_id} has no extractable text, skipping")
        return

    # 5. Chunk
    chunks = chunk_text(text, settings.chunk_size, settings.chunk_overlap)
    if not chunks:
        return

    # 6. Embed
    embeddings = embedder.embed(chunks)

    # 7. Delete old Qdrant points for this document
    vector_store.ensure_collection(tenant_id)
    vector_store.delete_document_points(tenant_id, document_id)

    # 8. Upsert new vectors
    vector_store.upsert_chunks(tenant_id, document_id, chunks, embeddings)

    # 9. Refresh PostgreSQL chunks
    async with pool.acquire() as conn:
        await conn.execute(
            "DELETE FROM document_chunks WHERE document_id = $1::uuid",
            document_id
        )
        await conn.executemany(
            """
            INSERT INTO document_chunks (id, document_id, tenant_id, chunk_text, chunk_index)
            VALUES ($1::uuid, $2::uuid, $3::uuid, $4, $5)
            """,
            [
                (str(uuid.uuid4()), document_id, tenant_id, chunk, i)
                for i, chunk in enumerate(chunks)
            ]
        )

    logger.info(f"Indexed {len(chunks)} chunks for document {document_id}")
