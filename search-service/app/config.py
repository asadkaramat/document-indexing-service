from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    postgres_url: str
    opensearch_url: str = "http://opensearch:9200"
    jwt_secret: str
    jwt_algorithm: str = "HS256"

    class Config:
        env_file = ".env"


settings = Settings()
