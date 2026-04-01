from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    postgres_url: str
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "documents"
    redis_url: str = "redis://redis:6379/0"
    redis_queue_name: str = "indexing_jobs"
    opensearch_url: str = "http://opensearch:9200"
    jwt_secret: str
    jwt_algorithm: str = "HS256"

    max_file_size_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_tenant_storage_bytes: int = 1024 ** 3   # 1 GB

    class Config:
        env_file = ".env"


settings = Settings()
