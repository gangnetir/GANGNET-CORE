from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore")
    app_name: str = "GANGNET CORE"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    secret_key: str = Field(default="CHANGE-ME-BEFORE-DEPLOYMENT-32-CHARS", min_length=32)
    database_url: str = "sqlite:///./gangnet_core.db"
    master_username: str | None = None
    master_password_hash: str | None = None
    master_bot_token: str | None = None
    master_telegram_admin_ids: str | None = None
    fernet_key: str | None = None
    pasarguard_base_url: str | None = None
    pasarguard_api_key: str | None = None
    pasarguard_username: str | None = None
    pasarguard_password: str | None = None
    pasarguard_timeout_seconds: float = 15.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
