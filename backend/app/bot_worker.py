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
from app.models import BotCredential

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
        rows = (await db.scalars(select(BotCredential).where(BotCredential.is_active.is_(True)))).all()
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
    async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
        me = await client.get("/api/v1/reseller/me", headers={"Authorization": f"Bearer {access_token}"})
        if me.status_code == 403:
            return access_token, "master"
        if me.is_success:
            return access_token, "reseller"
        # Master bots are allowed to use master endpoints instead.
        tenants = await client.get("/api/v1/master/tenants", headers={"Authorization": f"Bearer {access_token}"})
        tenants.raise_for_status()
        return access_token, "master"


def make_dispatcher(access_token: str, role: str) -> Dispatcher:
    router = Router()

    @router.message(Command("start"))
    async def start(message: Message):
        if role == "master":
            await message.answer("🪽 GANGNET CORE\nربات مادر فعال است.\nدستور /tenants برای فهرست نمایندگی‌ها")
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.get("/api/v1/reseller/me", headers={"Authorization": f"Bearer {access_token}"})
        if response.is_success:
            tenant = response.json()["tenant"]
            await message.answer(f"🪽 {tenant['name']}\nربات نمایندگی فعال است.")
        else:
            await message.answer("حساب نمایندگی در دسترس نیست. با پشتیبانی تماس بگیرید.")

    @router.message(Command("me"))
    async def me(message: Message):
        if role == "master":
            await message.answer("حساب مادر GANGNET فعال است.")
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.get("/api/v1/reseller/me", headers={"Authorization": f"Bearer {access_token}"})
        if not response.is_success:
            await message.answer("امکان دریافت اطلاعات حساب وجود ندارد.")
            return
        data = response.json()
        await message.answer(f"نمایندگی: {data['tenant']['name']}\nکیف پول: {data['wallet_balance']}")

    @router.message(Command("tenants"))
    async def tenants(message: Message):
        if role != "master":
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.get("/api/v1/master/tenants", headers={"Authorization": f"Bearer {access_token}"})
        if not response.is_success:
            await message.answer("خطا در دریافت فهرست نمایندگی‌ها.")
            return
        rows = response.json()
        summary = "\n".join(f"• {x['name']} — {x['status']}" for x in rows[:30]) or "هنوز نمایندگی ثبت نشده است."
        await message.answer(summary)

    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    return dispatcher


async def run_one(token: str):
    bot = Bot(token)
    try:
        access_token, role = await authenticate_bot(token)
        dispatcher = make_dispatcher(access_token, role)
        log.info("Starting %s bot (%s)", role, hashlib.sha256(token.encode()).hexdigest()[:10])
        await dispatcher.start_polling(bot, handle_signals=False, close_bot_session=False)
    finally:
        await bot.session.close()


async def main():
    tasks: dict[str, asyncio.Task] = {}
    while True:
        tokens = await load_bot_tokens()
        active = {hashlib.sha256(t.encode()).hexdigest(): t for t in tokens}
        for key in list(tasks):
            if key not in active:
                tasks.pop(key).cancel()
        for key, token in active.items():
            if key not in tasks or tasks[key].done():
                tasks[key] = asyncio.create_task(run_one(token))
        await asyncio.sleep(30)


if __name__ == "__main__":
    asyncio.run(main())
