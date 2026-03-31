from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    postgres_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expiry_hours: int = 24
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str = "http://localhost:3000/auth/callback"

    class Config:
        env_file = ".env"


settings = Settings()
