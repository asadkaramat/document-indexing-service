import io
import asyncio
from minio import Minio
from app.config import settings

_client: Minio | None = None


def get_minio_client() -> Minio:
    global _client
    if _client is None:
        _client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=False,
        )
    return _client


async def ensure_bucket():
    client = get_minio_client()
    def _ensure():
        if not client.bucket_exists(settings.minio_bucket):
            client.make_bucket(settings.minio_bucket)
    await asyncio.to_thread(_ensure)


async def upload_object(object_path: str, data: bytes):
    client = get_minio_client()
    def _upload():
        client.put_object(
            settings.minio_bucket,
            object_path,
            io.BytesIO(data),
            length=len(data),
            content_type="application/octet-stream",
        )
    await asyncio.to_thread(_upload)


async def download_object(object_path: str) -> bytes:
    client = get_minio_client()
    def _download():
        response = client.get_object(settings.minio_bucket, object_path)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()
    return await asyncio.to_thread(_download)


async def delete_object(object_path: str):
    client = get_minio_client()
    await asyncio.to_thread(client.remove_object, settings.minio_bucket, object_path)
