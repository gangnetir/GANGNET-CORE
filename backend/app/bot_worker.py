import asyncio
import hashlib
import json
import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

import httpx
from aiogram import Bot, Dispatcher, Router
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.filters import Command
from aiogram.types import Message, TelegramObject
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select

from app.core.config import get_settings
from app.db import SessionLocal
from app.models import BotCredential, Tenant

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("gangnet.bot-worker")
settings = get_settings()
API_URL = "http://api:8000" if settings.environment == "production" else "http://127.0.0.1:8000"


@dataclass(frozen=True)
class BotRuntime:
    token: str
    role: str
    allowed_telegram_ids: frozenset[str]


def parse_telegram_ids(value: str | None) -> frozenset[str]:
    if not value:
        return frozenset()
    ids = {item.strip() for item in value.split(",") if item.strip()}
    return frozenset(item for item in ids if item.isdigit() and 5 <= len(item) <= 15)


async def load_bot_configs() -> list[BotRuntime]:
    configs: list[BotRuntime] = []
    master_ids = parse_telegram_ids(settings.master_telegram_admin_ids)
    if settings.master_bot_token:
        if master_ids:
            configs.append(BotRuntime(settings.master_bot_token, "master", master_ids))
        else:
            log.error("Master bot is disabled: MASTER_TELEGRAM_ADMIN_IDS is empty or invalid")
    if not settings.fernet_key:
        return configs
    cipher = Fernet(settings.fernet_key.encode())
    async with SessionLocal() as db:
        query = select(BotCredential).join(Tenant, Tenant.id == BotCredential.tenant_id).where(
            BotCredential.is_active.is_(True), Tenant.status == "active"
        )
        rows = (await db.scalars(query)).all()
        for row in rows:
            try:
                stored_ids = json.loads(row.allowed_telegram_ids or "[]")
            except (TypeError, json.JSONDecodeError):
                log.error("Invalid operator allowlist format for bot credential id=%s", row.id)
                continue
            if not isinstance(stored_ids, list):
                log.error("Invalid operator allowlist type for bot credential id=%s", row.id)
                continue
            allowed_ids = parse_telegram_ids(",".join(str(item) for item in stored_ids))
            if not allowed_ids:
                log.error("Reseller bot credential id=%s has no valid operator allowlist; skipping", row.id)
                continue
            try:
                token = cipher.decrypt(row.token_ciphertext.encode()).decode()
            except (InvalidToken, ValueError):
                log.error("Could not decrypt bot credential id=%s", row.id)
                continue
            configs.append(BotRuntime(token, "reseller", allowed_ids))
    unique: dict[str, BotRuntime] = {}
    for config in configs:
        unique[hashlib.sha256(config.token.encode()).hexdigest()] = config
    return list(unique.values())


class AllowlistMiddleware(BaseMiddleware):
    def __init__(self, allowed_ids: frozenset[str]):
        self.allowed_ids = allowed_ids

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is None or str(user.id) not in self.allowed_ids:
            if isinstance(event, Message):
                command = (event.text or "").strip().split(maxsplit=1)[0].split("@")[0] if event.text else ""
                if command not in {"/myid", "/id"}:
                    await event.answer("⛔ دسترسی به این ربات برای حساب شما فعال نیست. برای دریافت شناسه خود، /myid را بفرستید.")
                    return None
        return await handler(event, data)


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
        raise RuntimeError("Bot is authenticated but its tenant is inactive or not provisioned")


def make_dispatcher(token_state: dict[str, str], role: str, allowed_ids: frozenset[str]) -> Dispatcher:
    router = Router()

    def auth_headers():
        return {"Authorization": "Bearer " + token_state["access_token"]}

    @router.message(Command("myid", "id"))
    async def my_id(message: Message):
        if message.from_user:
            await message.answer(f"شناسه تلگرام شما: {message.from_user.id}")

    @router.message(Command("start"))
    async def start(message: Message):
        if role == "master":
            await message.answer("🪽 GANGNET CORE\nربات مادر فعال است.\n/tenants — فهرست نمایندگی‌ها\n/newtenant — ایجاد نمایندگی\n/setprice — قیمت‌گذاری نمایندگی")
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.get("/api/v1/reseller/me", headers=auth_headers())
        if response.is_success:
            tenant = response.json()["tenant"]
            await message.answer(f"🪽 {tenant['name']}\nربات نمایندگی فعال است.\n/me — اطلاعات حساب\n/wallet — موجودی\n/customers — مشتریان\n/users — اکانت‌ها\n/createuser — ساخت اکانت\n/getsub — دریافت لینک اشتراک")
        else:
            await message.answer("حساب نمایندگی در دسترس نیست. با پشتیبانی تماس بگیرید.")

    @router.message(Command("me"))
    async def me(message: Message):
        if role == "master":
            await message.answer("حساب مادر GANGNET فعال است.")
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.get("/api/v1/reseller/me", headers=auth_headers())
        if response.is_success:
            data = response.json()
            await message.answer(f"نمایندگی: {data['tenant']['name']}\nوضعیت: {data['tenant']['status']}\nکیف پول: {data['wallet_balance']}")
        else:
            await message.answer("امکان دریافت اطلاعات حساب وجود ندارد.")

    @router.message(Command("wallet"))
    async def wallet(message: Message):
        if role != "reseller":
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.get("/api/v1/reseller/me", headers=auth_headers())
        if response.is_success:
            await message.answer(f"موجودی کیف پول: {response.json()['wallet_balance']}")
        else:
            await message.answer("دریافت موجودی ناموفق بود.")

    @router.message(Command("customers"))
    async def customers(message: Message):
        if role != "reseller":
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.get("/api/v1/reseller/customers", headers=auth_headers())
        if not response.is_success:
            await message.answer("دریافت مشتریان ناموفق بود.")
            return
        rows = response.json()
        summary = "\n".join(f"• {x['display_name'] or 'بدون نام'} — {x['telegram_id']}" for x in rows[:30])
        await message.answer(summary or "هنوز مشتری ثبت نشده است.")

    @router.message(Command("addcustomer"))
    async def add_customer(message: Message):
        if role != "reseller":
            return
        parts = (message.text or "").split(maxsplit=2)
        if len(parts) < 2:
            await message.answer("روش استفاده: /addcustomer <telegram_id> [name]")
            return
        payload = {"telegram_id": parts[1], "display_name": parts[2] if len(parts) > 2 else ""}
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.post("/api/v1/reseller/customers", json=payload, headers=auth_headers())
        if response.status_code == 409:
            await message.answer("این مشتری قبلاً در نمایندگی شما ثبت شده است.")
        elif response.is_success:
            await message.answer("مشتری با موفقیت ثبت شد.")
        else:
            await message.answer("ثبت مشتری ناموفق بود.")

    @router.message(Command("users"))
    async def users(message: Message):
        if role != "reseller":
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.get("/api/v1/reseller/users", headers=auth_headers())
        if not response.is_success:
            await message.answer("دریافت اکانت‌ها ناموفق بود.")
            return
        rows = response.json()
        summary = "\n".join(f"• {x['username']} — {x['data_limit_bytes']} bytes" for x in rows[:30])
        await message.answer(summary or "هنوز اکانتی ساخته نشده است.")

    @router.message(Command("createuser"))
    async def create_user(message: Message):
        if role != "reseller":
            return
        parts = (message.text or "").split()
        if len(parts) != 4:
            await message.answer("روش استفاده:\n/createuser username traffic_GB expire_days")
            return
        try:
            payload = {"username": parts[1], "traffic_gb": int(parts[2]), "expire_days": int(parts[3])}
        except ValueError:
            await message.answer("حجم و مدت باید عدد صحیح باشند.")
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=45) as client:
            response = await client.post("/api/v1/reseller/users", json=payload, headers=auth_headers())
        if response.is_success:
            data = response.json()
            await message.answer(f"اکانت ساخته شد.\nنام کاربری: {data['username']}\nحجم: {data['traffic_gb']} GB\nمدت: {data['expire_days']} روز\nلینک اشتراک:\n{data['subscription_url']}")
        elif response.status_code == 409:
            await message.answer("نام کاربری تکراری است یا نمایندگی هنوز به حساب PasarGuard متصل نشده.")
        else:
            await message.answer("ساخت اکانت انجام نشد؛ وضعیت اتصال پنل و سهمیه را بررسی کنید.")

    @router.message(Command("getsub"))
    async def get_subscription(message: Message):
        if role != "reseller":
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) != 2:
            await message.answer("روش استفاده: /getsub username")
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.get(f"/api/v1/reseller/users/{parts[1]}/subscription", headers=auth_headers())
        if response.is_success:
            await message.answer(f"لینک اشتراک {parts[1]}:\n{response.json()['subscription_url']}")
        else:
            await message.answer("اشتراک پیدا نشد.")

    @router.message(Command("tenants"))
    async def tenants(message: Message):
        if role != "master":
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.get("/api/v1/master/tenants", headers=auth_headers())
        if not response.is_success:
            await message.answer("خطا در دریافت فهرست نمایندگی‌ها.")
            return
        rows = response.json()
        summary = "\n".join(f"• {x['name']} — {x['status']}" for x in rows[:30])
        await message.answer(summary or "هنوز نمایندگی ثبت نشده است.")

    @router.message(Command("setprice"))
    async def set_price(message: Message):
        if role != "master":
            return
        parts = (message.text or "").split()
        if len(parts) != 3:
            await message.answer("روش استفاده: /setprice tenant_id price_per_gb")
            return
        try:
            price = float(parts[2])
            if price < 0:
                raise ValueError
        except ValueError:
            await message.answer("قیمت باید عدد مثبت یا صفر باشد.")
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.patch(
                f"/api/v1/master/tenants/{parts[1]}/pricing",
                json={"price_per_gb": price},
                headers=auth_headers(),
            )
        if response.is_success:
            await message.answer(f"قیمت هر گیگابایت تنظیم شد: {response.json()['price_per_gb']}")
        else:
            await message.answer("تنظیم قیمت ناموفق بود؛ شناسه نمایندگی را بررسی کنید.")

    @router.message(Command("newtenant"))
    async def new_tenant(message: Message):
        if role != "master":
            return
        raw = (message.text or "").partition(" ")[2]
        parts = [part.strip() for part in raw.split("|")]
        if len(parts) != 3:
            await message.answer("روش استفاده:\n/newtenant slug | نام نمایندگی | quota_bytes")
            return
        try:
            payload = {"slug": parts[0], "name": parts[1], "quota_bytes": int(parts[2])}
        except ValueError:
            await message.answer("quota_bytes باید عدد صحیح باشد.")
            return
        async with httpx.AsyncClient(base_url=API_URL, timeout=15) as client:
            response = await client.post("/api/v1/master/tenants", json=payload, headers=auth_headers())
        if response.status_code == 409:
            await message.answer("این شناسه نمایندگی قبلاً ثبت شده است.")
        elif response.is_success:
            tenant = response.json()
            await message.answer(f"نمایندگی ایجاد شد.\nشناسه: {tenant['id']}\nوضعیت: {tenant['status']}\nبرای فعال‌سازی، حساب و نقش اختصاصی PasarGuard باید متصل شود.")
        else:
            await message.answer("ساخت نمایندگی ناموفق بود.")

    router.message.middleware(AllowlistMiddleware(allowed_ids))
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    return dispatcher


async def run_one(config: BotRuntime) -> None:
    bot = Bot(config.token)
    try:
        access_token, role = await authenticate_bot(config.token)
        if role != config.role:
            raise RuntimeError("Bot role does not match its stored configuration")
        token_state = {"access_token": access_token}
        dispatcher = make_dispatcher(token_state, role, config.allowed_telegram_ids)

        async def refresh_token() -> None:
            while True:
                await asyncio.sleep(20 * 60)
                refreshed_token, refreshed_role = await authenticate_bot(config.token)
                if refreshed_role != role:
                    raise RuntimeError("Bot role changed; worker will stop")
                token_state["access_token"] = refreshed_token
                log.info("Refreshed %s bot API session", role)

        fingerprint = hashlib.sha256(config.token.encode()).hexdigest()[:10]
        log.info("Starting %s Telegram bot fingerprint=%s", role, fingerprint)
        polling_task = asyncio.create_task(
            dispatcher.start_polling(bot, handle_signals=False, close_bot_session=False)
        )
        refresh_task = asyncio.create_task(refresh_token())
        done, pending = await asyncio.wait(
            {polling_task, refresh_task}, return_when=asyncio.FIRST_COMPLETED
        )
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            await task
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("Telegram bot worker stopped")
    finally:
        await bot.session.close()


async def main() -> None:
    tasks: dict[str, asyncio.Task] = {}
    while True:
        configs = await load_bot_configs()
        active = {hashlib.sha256(config.token.encode()).hexdigest(): config for config in configs}
        for key in list(tasks):
            if key not in active:
                tasks.pop(key).cancel()
        for key, config in active.items():
            if key not in tasks or tasks[key].done():
                tasks[key] = asyncio.create_task(run_one(config))
        await asyncio.sleep(30)


if __name__ == "__main__":
    asyncio.run(main())
