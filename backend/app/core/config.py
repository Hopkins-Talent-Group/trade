"""Application configuration from environment variables."""

from pathlib import Path
from typing import List
from urllib.parse import urlsplit

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings

from app.market_data import DEFAULT_DIR


class Settings(BaseSettings):
    # Application
    APP_NAME: str = "Trading Analysis Intelligence API"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"

    # Security
    SECRET_KEY: str = "change-me-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    GOOGLE_CLIENT_ID: str = ""
    LOCAL_TEST_ADMIN_PASSWORD: SecretStr | None = None
    AUTH_FRONTEND_ORIGIN: str = "http://localhost:3000"
    ALLOWED_HOSTS: List[str] = ["*"]
    CORS_ORIGINS: List[str] = ["http://localhost:3000"]

    # Database
    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/trade"

    MARKET_DATA_DIR: Path = DEFAULT_DIR

    # Redis / Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # AI Providers
    OPENAI_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    AI_PROVIDER: str = "openai"  # openai | anthropic
    AI_MODEL: str = "gpt-4o-mini"

    # C++ Engine bridge
    CPP_ENGINE_PATH: str = str(Path(__file__).resolve().parents[3] / "build" / "mnq-robot")
    CPP_ENGINE_ENABLED: bool = False

    @model_validator(mode="after")
    def validate_production(self):
        if self.GOOGLE_CLIENT_ID:
            url = urlsplit(self.AUTH_FRONTEND_ORIGIN)
            local = self.ENVIRONMENT != "production" and url.hostname in {"localhost", "127.0.0.1", "::1"}
            if (not url.hostname or url.username or url.password or url.path or url.query or url.fragment
                    or (url.scheme != "https" and not (local and url.scheme == "http"))):
                raise ValueError("Set AUTH_FRONTEND_ORIGIN to the exact HTTPS frontend origin or local development origin")
        if self.ENVIRONMENT == "production":
            if self.DEBUG:
                raise ValueError("Production requires DEBUG=false")
            if len(self.SECRET_KEY) < 32 or self.SECRET_KEY == "replace-with-a-long-random-string":
                raise ValueError("Set a private SECRET_KEY of at least 32 characters in production")
        return self

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


settings = Settings()
