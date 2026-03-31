from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    postgres_url: str
    qdrant_url: str = "http://qdrant:6333"
    jwt_secret: str
    jwt_algorithm: str = "HS256"

    class Config:
        env_file = ".env"


settings = Settings()
