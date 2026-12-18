from contextlib import asynccontextmanager

from cryptography.fernet import Fernet
from fastapi import FastAPI

from app import models  # noqa: F401
from app.api.routes import router
from app.core.config import get_settings
from app.db import Base, engine

settings = get_settings()


def validate_production_settings() -> None:
    if settings.environment != "production":
        return
    if settings.secret_key.startswith("CHANGE-ME") or len(settings.secret_key) < 32:
        raise RuntimeError("A strong SECRET_KEY is required in production")
    if not settings.master_username or not settings.master_password_hash:
        raise RuntimeError("MASTER_USERNAME and MASTER_PASSWORD_HASH are required")
    if not settings.master_bot_token:
        raise RuntimeError("MASTER_BOT_TOKEN is required for the master Telegram bot")
    admin_ids = [item.strip() for item in (settings.master_telegram_admin_ids or "").split(",") if item.strip()]
    if not admin_ids or any(not item.isdigit() or not 5 <= len(item) <= 15 for item in admin_ids):
        raise RuntimeError("MASTER_TELEGRAM_ADMIN_IDS must contain one or more valid numeric Telegram user IDs")
    if not settings.pasarguard_base_url:
        raise RuntimeError("PASARGUARD_BASE_URL is required")
    if not settings.pasarguard_api_key:
        raise RuntimeError("PASARGUARD_API_KEY is required in production")
    if not settings.pasarguard_base_url.startswith("https://"):
        raise RuntimeError("PASARGUARD_BASE_URL must use HTTPS in production")
    if not settings.fernet_key:
        raise RuntimeError("FERNET_KEY is required in production")
    try:
        Fernet(settings.fernet_key.encode())
    except Exception as exc:
        raise RuntimeError("FERNET_KEY is invalid") from exc
    if not settings.database_url.startswith(("postgresql://", "postgresql+asyncpg://")):
        raise RuntimeError("Production must use PostgreSQL")


@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_production_settings()
    if settings.environment == "development":
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(title=settings.app_name, version="0.3.0", lifespan=lifespan)
app.include_router(router, prefix=settings.api_prefix)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "GANGNET CORE", "version": "0.3.0"}
