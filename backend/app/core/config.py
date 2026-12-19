from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "NIRIKSHAK"
    APP_ENV: str = "development"
    APP_VERSION: str = "1.0.0"
    DEMO_MODE: bool = True
    DEBUG: bool = False

    # Default local DB is SQLite for zero-daemon startup; override with PostgreSQL URI in Docker/prod.
    DATABASE_URL: str = f"sqlite:///{(BACKEND_ROOT / 'nirikshak_dev.db').as_posix()}"

    JWT_SECRET_KEY: str = "nirikshak-dev-only-change-in-production-64byte-secret-key-26231"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ACCOUNT_LOCKOUT_ATTEMPTS: int = 5
    ACCOUNT_LOCKOUT_MINUTES: int = 15

    SIGNING_KEY_ID: str = "ncb-demo-ed25519-2026-01"
    SIGNING_PRIVATE_KEY_PATH: str = str(BACKEND_ROOT / "keys" / "ed25519_private.pem")
    SIGNING_PUBLIC_KEY_PATH: str = str(BACKEND_ROOT / "keys" / "ed25519_public.pem")

    STORAGE_DIR: str = str(BACKEND_ROOT / "storage")
    MAX_UPLOAD_SIZE_MB: int = 12
    ALLOWED_IMAGE_MIME_TYPES: str = "image/jpeg,image/png,image/webp"
    DATA_RETENTION_DAYS: int = 2555

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    RATE_LIMIT_LOGIN_PER_MINUTE: int = 20
    RATE_LIMIT_API_PER_MINUTE: int = 300

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def allowed_mime_set(self) -> set[str]:
        return {m.strip().lower() for m in self.ALLOWED_IMAGE_MIME_TYPES.split(",") if m.strip()}

    @property
    def storage_path(self) -> Path:
        p = Path(self.STORAGE_DIR)
        (p / "images").mkdir(parents=True, exist_ok=True)
        (p / "exports").mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
