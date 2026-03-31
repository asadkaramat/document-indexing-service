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

    chunk_size: int = 200
    chunk_overlap: int = 20

    class Config:
        env_file = ".env"


settings = Settings()
