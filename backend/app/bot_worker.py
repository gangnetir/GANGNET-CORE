import asyncio
import hashlib
import logging
from collections.abc import Iterable

import httpx
from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import Message
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select

from app.core.config import get_settings
from app.db import SessionLocal
from app.models import BotCredential, Tenant

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("gangnet.bot-worker")
settings = get_settings()
API_URL = "http://api:8000" if settings.environment == "production" else "http://127.0.0.1:8000"


async def load_bot_tokens() -> list[str]:
    tokens: list[str] = []
    if settings.master_bot_token:
        tokens.append(settings.master_bot_token)
    if not settings.fernet_key:
        return tokens
    cipher = Fernet(settings.fernet_key.encode())
    async with SessionLocal() as db:
        rows = (await db.scalars(select(BotCredential).join(Tenant, Tenant.id == BotCredential.tenant_id).where(BotCredential.is_active.is_(True), Tenant.status == "active"))).all()
        for row in rows:
            try:
                tokens.append(cipher.decrypt(row.token_ciphertext.encode()).decode())
            except (InvalidToken, ValueError):
                log.error("A stored bot token could not be decrypted; credential id=%s", row.id)
    return list(dict.fromkeys(tokens))


async def authenticate_bot(token: str) -> tuple[str, str]:
    async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
        response = await client.post("/api/v1/auth/bot", json={"bot_token": token})
        response.raise_for_status()
        access_token = response.json()["access_token"]
        headers = {"Authorization": f"Bearer {access_token}"}
        master_check = await client.get("/api/v1/master/tenants", headers=headers)
        if master_check.is_success:
            return access_token, "master"
        reseller_check = await client.get("/api/v1/reseller/me", headers=headers)
        if reseller_check.is_success:
            return access_token, "reseller"
        raise RuntimeError("Bot identity is authenticated but its tenant is not active")

