"""Application configuration loaded from environment variables."""

from functools import lru_cache
import secrets
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "FASHIONVERSE AI"
    app_env: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Security & JWT
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    integration_encryption_key: str = ""

    # Database
    database_mode: Literal["sqlite", "supabase"] = "sqlite"
    sqlite_path: str = "./fashionverse_dev.db"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_db_url: str = ""

    # Cache
    redis_url: str = ""

    # AI / RAG
    gemini_api_key: str = ""
    gemini_model_fast: str = "gemini-2.5-flash"
    gemini_model_pro: str = "gemini-2.5-pro"
    embedding_provider: Literal["local", "gemini", "hashed_fallback"] = "hashed_fallback"

    # Image Gen / VTON / Avatar
    # Default to zero-key free 'pollinations' (with automatic AI Horde fallback) so AI Stylist,
    # Outfit Creator, and Virtual Studio return real photorealistic model images out of the box.
    # Paid providers (gemini | huggingface | openai) activate only when their API keys are provided.
    image_gen_provider: str = "pollinations"
    image_gen_api_key: str = ""
    image_gen_model: str = ""
    pollinations_api_key: str = ""
    hf_token: str = ""
    vton_provider: str = "none"
    vton_api_key: str = ""
    video_gen_provider: str = "none"
    video_gen_api_key: str = ""
    avatar_3d_provider: str = "parametric"

    # Notification Integrations
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_refresh_TOKEN: str = ""
    ms_graph_client_id: str = ""
    ms_graph_client_secret: str = ""
    ms_graph_tenant_id: str = ""
    telegram_bot_token: str = ""

    # Razorpay Standard Checkout. Live mode remains separately gated.
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    razorpay_mode: Literal["test", "live"] = "test"
    allow_live_payments: bool = False

    # Limits
    rate_limit_requests_per_minute: int = Field(default=120, ge=10, le=5000)
    ai_rate_limit_per_minute: int = Field(default=20, ge=2, le=500)
    max_upload_size_mb: int = Field(default=5, ge=1, le=20)
    url_fetch_timeout_seconds: int = Field(default=8, ge=2, le=20)
    url_fetch_max_bytes: int = Field(default=2_097_152, ge=65_536, le=10_485_760)

    @model_validator(mode="after")
    def validate_security_configuration(self) -> "Settings":
        unsafe_dev_secrets = {
            "dev-only-fashionverse-secret-change-in-production-32chars",
            "change-me-to-a-long-random-secret-key-min-32-chars",
        }
        if self.jwt_secret in unsafe_dev_secrets:
            self.jwt_secret = ""
        if not self.jwt_secret:
            if self.app_env == "production":
                raise ValueError("JWT_SECRET must be configured with at least 32 random characters in production.")
            self.jwt_secret = secrets.token_urlsafe(48)
        if self.app_env == "production":
            if self.debug:
                raise ValueError("DEBUG must be false in production.")
            if len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be at least 32 characters in production.")
            if "*" in self.cors_origin_list:
                raise ValueError("CORS_ORIGINS cannot contain '*' in production.")
        if self.database_mode != "sqlite":
            raise ValueError("This project currently has a SQLite database adapter only. Set DATABASE_MODE=sqlite; Supabase is not connected.")
        if self.razorpay_mode == "live":
            raise ValueError("Live Razorpay mode is locked in this implementation. Keep RAZORPAY_MODE=test until separately approved and implemented.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def integration_status(self) -> dict[str, bool]:
        provider = self.image_gen_provider.lower().strip()
        img_ready = (
            provider == "pollinations"
            or (provider == "gemini" and bool(self.image_gen_api_key or self.gemini_api_key))
            or (provider == "huggingface" and bool(self.image_gen_api_key or self.hf_token))
            or (provider == "openai" and bool(self.image_gen_api_key))
        )
        return {
            "supabase": False,
            "redis": bool(self.redis_url),
            "gemini": bool(self.gemini_api_key),
            "image_gen": img_ready,
            "vton": bool(self.vton_provider != "none" and (self.vton_api_key or self.hf_token)),
            "video_gen": bool(self.video_gen_provider != "none" and self.video_gen_api_key),
            "whatsapp": bool(self.whatsapp_access_token and self.whatsapp_phone_number_id),
            "gmail": bool(self.gmail_client_id and self.gmail_client_secret),
            "ms_graph": bool(self.ms_graph_client_id and self.ms_graph_client_secret),
            "telegram": bool(self.telegram_bot_token),
            "razorpay_test": bool(self.razorpay_key_id and self.razorpay_key_secret) and self.razorpay_mode == "test",
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
