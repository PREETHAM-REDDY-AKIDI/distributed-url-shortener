"""
Application settings loaded from environment variables.
Uses pydantic-settings for type-safe configuration with .env file support.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ── Application ──────────────────────────────────────────────
    APP_NAME: str = "Distributed URL Shortener"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    BASE_URL: str = "http://localhost:8000"

    # ── Database (PostgreSQL) ────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/url_shortener"

    # ── Redis ────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_URL_CACHE_TTL: int = 3600  # 1 hour in seconds

    # ── JWT Authentication ───────────────────────────────────────
    SECRET_KEY: str = "change-me-in-production-use-a-long-random-string"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # ── Rate Limiting ────────────────────────────────────────────
    RATE_LIMIT_AUTHENTICATED: int = 100  # requests per window
    RATE_LIMIT_ANONYMOUS: int = 30       # requests per window
    RATE_LIMIT_WINDOW_SECONDS: int = 60  # window size

    # ── URL Settings ─────────────────────────────────────────────
    MAX_CUSTOM_ALIAS_LENGTH: int = 30
    MIN_CUSTOM_ALIAS_LENGTH: int = 3
    DEFAULT_URL_EXPIRY_DAYS: int | None = None  # None = no default expiry

    # ── GeoIP ────────────────────────────────────────────────────
    GEOIP_DB_PATH: str = "GeoLite2-City.mmdb"

    # ── CORS ─────────────────────────────────────────────────────
    ALLOWED_ORIGINS: list[str] = ["*"]


# Singleton settings instance
settings = Settings()
