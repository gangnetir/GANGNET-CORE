import hmac
import hashlib
from decimal import Decimal
from typing import Annotated

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Principal, master_only, tenant_only
from app.core.auth import create_access_token, verify_password
from app.core.config import get_settings
from app.db import get_db
from app.integrations.pasarguard.master_service import MasterPasarGuardService
from app.integrations.pasarguard.tenant_service import TenantPasarGuardService
from app.models import AuditEvent, BotCredential, Customer, LedgerEntry, Tenant, VPNAccount, Wallet
from app.schemas import BotLogin, BotRegister, CustomerCreate, LoginIn, PasarGuardAdminLink, TenantBrandUpdate, TenantCreate, TenantOut, TenantPricingUpdate, TenantStatusUpdate, TenantPasarGuardProvision, TokenOut, VPNUserCreate, WalletCredit, WalletDebit

router = APIRouter()
DB = Annotated[AsyncSession, Depends(get_db)]


def _fernet() -> Fernet:
    key = get_settings().fernet_key
    if not key:
        raise HTTPException(503, "FERNET_KEY is not configured")
    try:
        return Fernet(key.encode())
    except Exception as exc:
        raise HTTPException(503, "FERNET_KEY is invalid") from exc


async def _telegram_bot_identity(token: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(f"https://api.telegram.org/bot{token}/getMe")
            response.raise_for_status()
            payload = response.json()
        if not payload.get("ok") or not payload.get("result", {}).get("is_bot"):
            raise ValueError("Telegram rejected bot token")
        return payload["result"]
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(422, "Telegram bot token could not be verified") from exc


@router.post("/auth/master", response_model=TokenOut, tags=["auth"])
async def master_login(data: LoginIn):
    settings = get_settings()
    if not settings.master_username or not settings.master_password_hash:
        raise HTTPException(503, "Master credentials are not configured")
    if data.username != settings.master_username or not verify_password(data.password, settings.master_password_hash):
        raise HTTPException(401, "Invalid credentials")
    return TokenOut(access_token=create_access_token(data.username, "master"))


@router.post("/auth/bot", response_model=TokenOut, tags=["auth"])
async def bot_login(data: BotLogin, db: DB):
    settings = get_settings()
    if settings.master_bot_token and hmac.compare_digest(data.bot_token, settings.master_bot_token):
        return TokenOut(access_token=create_access_token("master-bot", "master"))
    fingerprint = hashlib.sha256(data.bot_token.encode()).hexdigest()
    row = await db.scalar(select(BotCredential).where(
        BotCredential.token_fingerprint == fingerprint,
        BotCredential.is_active.is_(True),
        BotCredential.role == "reseller",
    ))
    if row is not None:
        try:
            stored = _fernet().decrypt(row.token_ciphertext.encode()).decode()
        except (InvalidToken, ValueError):
            raise HTTPException(503, "Stored bot credential could not be decrypted")
        if hmac.compare_digest(data.bot_token, stored):
            tenant = await db.get(Tenant, row.tenant_id)
            if tenant is not None and tenant.status == "active":
                return TokenOut(access_token=create_access_token(f"bot:{row.id}", "reseller", tenant.id))
    raise HTTPException(401, "Unknown or inactive bot")

@router.get("/master/pasarguard/connection", tags=["master"])
async def verify_pasarguard_connection(actor: Annotated[Principal, Depends(master_only)]):
    settings = get_settings()
    if not settings.pasarguard_base_url or not settings.pasarguard_api_key:
        raise HTTPException(503, "PasarGuard base URL or API key is not configured")
    try:
        result = await MasterPasarGuardService(
            base_url=settings.pasarguard_base_url,
            api_key=settings.pasarguard_api_key,
            timeout=settings.pasarguard_timeout_seconds,
        ).verify_connection()
    except Exception as exc:
        # Never expose upstream response bodies or credentials to API clients.
        raise HTTPException(502, "PasarGuard API connection verification failed") from exc
    return {
        "connected": True,
        "panel_version": result.panel_version,
        "admin_username": result.admin_username,
        "is_sudo": result.is_sudo,
    }


@router.post("/master/tenants", response_model=TenantOut, tags=["master"])
async def create_tenant(data: TenantCreate, db: DB, actor: Annotated[Principal, Depends(master_only)]):
    tenant = Tenant(slug=data.slug, name=data.name, brand_name=data.brand_name, brand_color=data.brand_color, logo_url=data.logo_url, quota_bytes=data.quota_bytes, price_per_gb=data.price_per_gb)
    db.add(tenant)
    await db.flush()
    db.add(Wallet(tenant_id=tenant.id, balance=Decimal("0")))
    db.add(AuditEvent(actor_role=actor.role, action="tenant.created", target_id=tenant.id))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Tenant slug already exists")
    await db.refresh(tenant)
    return tenant


@router.patch("/master/tenants/{tenant_id}/branding", tags=["master"])
async def update_tenant_branding(tenant_id: str, data: TenantBrandUpdate, db: DB, actor: Annotated[Principal, Depends(master_only)]):
    tenant = await db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "Tenant not found")
    tenant.brand_name = data.brand_name
    tenant.brand_color = data.brand_color
    tenant.logo_url = data.logo_url
    db.add(AuditEvent(actor_role=actor.role, action="tenant.branding_updated", tenant_id=tenant_id))
    await db.commit()
    return {"tenant_id": tenant_id, "brand_name": tenant.brand_name, "brand_color": tenant.brand_color, "logo_url": tenant.logo_url}


@router.patch("/master/tenants/{tenant_id}/pricing", tags=["master"])
async def update_tenant_pricing(tenant_id: str, data: TenantPricingUpdate, db: DB, actor: Annotated[Principal, Depends(master_only)]):
    tenant = await db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "Tenant not found")
    tenant.price_per_gb = data.price_per_gb
    db.add(AuditEvent(actor_role=actor.role, action="tenant.pricing_updated", tenant_id=tenant_id))
    await db.commit()
    return {"tenant_id": tenant_id, "price_per_gb": str(tenant.price_per_gb)}


@router.get("/master/tenants", response_model=list[TenantOut], tags=["master"])
async def list_tenants(db: DB, actor: Annotated[Principal, Depends(master_only)]):
    return (await db.scalars(select(Tenant).order_by(Tenant.created_at.desc()))).all()


@router.post("/master/tenants/{tenant_id}/bot", tags=["master"])
async def register_reseller_bot(tenant_id: str, data: BotRegister, db: DB, actor: Annotated[Principal, Depends(master_only)]):
    tenant = await db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "Tenant not found")
    identity = await _telegram_bot_identity(data.bot_token)
    fingerprint = hashlib.sha256(data.bot_token.encode()).hexdigest()
    duplicate = await db.scalar(select(BotCredential).where(BotCredential.token_fingerprint == fingerprint, BotCredential.tenant_id != tenant_id))
    if duplicate:
        raise HTTPException(409, "This Telegram bot is already assigned to another tenant")
    existing = await db.scalar(select(BotCredential).where(BotCredential.tenant_id == tenant_id, BotCredential.role == "reseller"))
    if existing:
        existing.token_ciphertext = _fernet().encrypt(data.bot_token.encode()).decode()
        existing.token_fingerprint = fingerprint
        existing.is_active = True
        bot_id = existing.id
    else:
        record = BotCredential(tenant_id=tenant_id, role="reseller", token_ciphertext=_fernet().encrypt(data.bot_token.encode()).decode(), token_fingerprint=fingerprint)
        db.add(record)
        await db.flush()
        bot_id = record.id
    db.add(AuditEvent(actor_role=actor.role, action="reseller_bot.registered", tenant_id=tenant_id, target_id=bot_id))
    await db.commit()
    return {"tenant_id": tenant_id, "bot_id": bot_id, "bot_username": identity.get("username"), "status": "registered"}


@router.post("/master/tenants/{tenant_id}/wallet/credit", tags=["master"])
async def credit_wallet(tenant_id: str, data: WalletCredit, db: DB, actor: Annotated[Principal, Depends(master_only)]):
    wallet = await db.scalar(select(Wallet).where(Wallet.tenant_id == tenant_id).with_for_update())
    if wallet is None:
        raise HTTPException(404, "Tenant wallet not found")
    if await db.scalar(select(LedgerEntry.id).where(LedgerEntry.reference == data.reference)):
        raise HTTPException(409, "Duplicate financial reference")
    wallet.balance += data.amount
    db.add(LedgerEntry(tenant_id=tenant_id, amount=data.amount, balance_after=wallet.balance,
                       entry_type="credit", reference=data.reference, description=data.description))
    db.add(AuditEvent(actor_role=actor.role, action="wallet.credited", tenant_id=tenant_id))
    await db.commit()
    return {"tenant_id": tenant_id, "balance": str(wallet.balance)}





@router.get("/master/pasarguard/inbounds", tags=["master"])
async def list_pasarguard_inbounds(actor: Annotated[Principal, Depends(master_only)]):
    settings = get_settings()
    try:
        async with PasarguardAPI(
            base_url=settings.pasarguard_base_url,
            api_key=settings.pasarguard_api_key,
            verify=True,
            timeout=settings.pasarguard_timeout_seconds,
        ) as api:
            return {"inbounds": await api.get_inbounds()}
    except Exception as exc:
        raise HTTPException(502, "Could not retrieve PasarGuard inbound tags") from exc


@router.post("/master/tenants/{tenant_id}/provision", tags=["master"])
async def provision_tenant_pasarguard(
    tenant_id: str,
    data: TenantPasarGuardProvision,
    db: DB,
    actor: Annotated[Principal, Depends(master_only)],
):
    tenant = await db.scalar(select(Tenant).where(Tenant.id == tenant_id).with_for_update())
    if tenant is None:
        raise HTTPException(404, "Tenant not found")
    if tenant.pg_admin_id or tenant.pg_role_id or tenant.pg_group_id:
        raise HTTPException(409, "This tenant already has PasarGuard resources linked")
    settings = get_settings()
    service = MasterPasarGuardService(
        base_url=settings.pasarguard_base_url or "",
        api_key=settings.pasarguard_api_key or "",
        timeout=settings.pasarguard_timeout_seconds,
    )
    try:
        provisioned = await service.provision_reseller_admin(
            tenant_slug=tenant.slug,
            admin_username=data.admin_username,
            quota_bytes=tenant.quota_bytes,
            inbound_tags=data.inbound_tags,
        )
    except Exception as exc:
        await db.rollback()
        raise HTTPException(502, "PasarGuard reseller provisioning failed; no activation was performed") from exc

    tenant.pg_admin_id = provisioned.admin_id
    tenant.pg_admin_username = provisioned.admin_username
    tenant.pg_role_id = provisioned.role_id
    tenant.pg_group_id = provisioned.group_id
    tenant.pg_password_ciphertext = _fernet().encrypt(provisioned.admin_password.encode()).decode()
    tenant.status = "active"
    db.add(AuditEvent(
        actor_role=actor.role,
        action="pasarguard.reseller_provisioned",
        tenant_id=tenant_id,
        target_id=str(provisioned.admin_id),
    ))
    try:
        await db.commit()
    except Exception as exc:
        await db.rollback()
        await service.cleanup_reseller_admin(
            admin_id=provisioned.admin_id,
            role_id=provisioned.role_id,
            group_id=provisioned.group_id,
        )
        raise HTTPException(500, "Local provisioning record failed; remote cleanup was attempted") from exc

    return {
        "tenant_id": tenant_id,
        "status": "active",
        "admin_id": provisioned.admin_id,
        "admin_username": provisioned.admin_username,
        "admin_password": provisioned.admin_password,
        "role_id": provisioned.role_id,
        "group_id": provisioned.group_id,
        "inbound_tags": data.inbound_tags,
        "password_notice": "This password is shown once. Store it securely.",
    }


@router.put("/master/tenants/{tenant_id}/pasarguard-admin", tags=["master"])
async def attach_pasarguard_admin(tenant_id: str, data: PasarGuardAdminLink, db: DB, actor: Annotated[Principal, Depends(master_only)]):
    tenant = await db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "Tenant not found")
    settings = get_settings()
    try:
        await MasterPasarGuardService(
            base_url=settings.pasarguard_base_url or "",
            api_key=settings.pasarguard_api_key or "",
            timeout=settings.pasarguard_timeout_seconds,
        ).verify_reseller_admin(
            admin_id=data.admin_id,
            admin_username=data.admin_username,
            admin_password=data.admin_password,
            role_id=data.role_id,
            group_id=data.group_id,
        )
    except Exception as exc:
        raise HTTPException(409, "PasarGuard admin credentials or tenant role/group scope could not be verified") from exc
    tenant.pg_admin_id = data.admin_id
    tenant.pg_admin_username = data.admin_username
    tenant.pg_role_id = data.role_id
    tenant.pg_group_id = data.group_id
    tenant.pg_password_ciphertext = _fernet().encrypt(data.admin_password.encode()).decode()
    tenant.status = "active"
    db.add(AuditEvent(actor_role=actor.role, action="pasarguard.reseller_admin_linked", tenant_id=tenant_id, target_id=str(data.admin_id)))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "PasarGuard admin ID or username is already linked")
    return {"tenant_id": tenant_id, "status": "active", "pasarguard_admin_id": data.admin_id, "role_id": data.role_id, "group_id": data.group_id}


@router.patch("/master/tenants/{tenant_id}/status", tags=["master"])
async def update_tenant_status(tenant_id: str, data: TenantStatusUpdate, db: DB, actor: Annotated[Principal, Depends(master_only)]):
    tenant = await db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "Tenant not found")
    if data.status == "active" and (tenant.pg_admin_id is None or tenant.pg_role_id is None or tenant.pg_group_id is None):
        raise HTTPException(409, "PasarGuard admin, restricted role and group must be provisioned before activation")
    tenant.status = data.status
    db.add(AuditEvent(actor_role=actor.role, action=f"tenant.{data.status}", tenant_id=tenant_id))
    await db.commit()
    return {"tenant_id": tenant_id, "status": tenant.status}


@router.post("/reseller/wallet/debit", tags=["reseller"])
async def debit_wallet(data: WalletDebit, db: DB, actor: Annotated[Principal, Depends(tenant_only)]):
    wallet = await db.scalar(select(Wallet).where(Wallet.tenant_id == actor.tenant_id).with_for_update())
    if wallet is None:
        raise HTTPException(404, "Wallet not found")
    if await db.scalar(select(LedgerEntry.id).where(LedgerEntry.reference == data.reference)):
        raise HTTPException(409, "Duplicate financial reference")
    if wallet.balance < data.amount:
        raise HTTPException(402, "Insufficient wallet balance")
    wallet.balance -= data.amount
    db.add(LedgerEntry(tenant_id=actor.tenant_id, amount=-data.amount, balance_after=wallet.balance,
                       entry_type="debit", reference=data.reference, description=data.description))
    db.add(AuditEvent(actor_role=actor.role, action="wallet.debited", tenant_id=actor.tenant_id))
    await db.commit()
    return {"tenant_id": actor.tenant_id, "balance": str(wallet.balance)}


@router.post("/reseller/users", tags=["reseller"])
async def create_vpn_user(data: VPNUserCreate, db: DB, actor: Annotated[Principal, Depends(tenant_only)]):
    tenant = await db.scalar(select(Tenant).where(Tenant.id == actor.tenant_id).with_for_update())
    if tenant is None or tenant.status != "active":
        raise HTTPException(403, "Tenant is unavailable")
    required_bytes = data.traffic_gb * (1024 ** 3)
    if tenant.quota_bytes < required_bytes:
        raise HTTPException(402, "Insufficient reseller traffic quota")
    if not tenant.pg_admin_username or not tenant.pg_password_ciphertext or not tenant.pg_group_id or not tenant.pg_role_id:
        raise HTTPException(409, "This reseller has no linked restricted PasarGuard admin account")
    existing = await db.scalar(select(VPNAccount.id).where(
        VPNAccount.tenant_id == actor.tenant_id, VPNAccount.username == data.username
    ))
    if existing:
        raise HTTPException(409, "Username already exists in this reseller account")
    settings = get_settings()
    if not settings.pasarguard_base_url:
        raise HTTPException(503, "Central PasarGuard URL is not configured")
    wallet = await db.scalar(select(Wallet).where(Wallet.tenant_id == actor.tenant_id).with_for_update())
    if wallet is None:
        raise HTTPException(404, "Reseller wallet not found")
    total_price = tenant.price_per_gb * data.traffic_gb
    if wallet.balance < total_price:
        raise HTTPException(402, "Insufficient wallet balance")
    reference = f"vpn-create:{tenant.id}:{data.username}"
    if await db.scalar(select(LedgerEntry.id).where(LedgerEntry.reference == reference)):
        raise HTTPException(409, "This provisioning transaction was already processed")
    try:
        password = _fernet().decrypt(tenant.pg_password_ciphertext.encode()).decode()
        service = TenantPasarGuardService(
            base_url=settings.pasarguard_base_url,
            username=tenant.pg_admin_username,
            password=password,
            timeout=settings.pasarguard_timeout_seconds,
        )
        created = await service.create_user(
            username=data.username,
            traffic_gb=data.traffic_gb,
            expire_days=data.expire_days,
            group_id=tenant.pg_group_id,
            note=data.note,
        )
    except Exception as exc:
        await db.rollback()
        raise HTTPException(502, "PasarGuard user provisioning failed") from exc
    account = VPNAccount(
        tenant_id=actor.tenant_id,
        pg_user_id=created.id,
        username=created.username,
        data_limit_bytes=created.data_limit_bytes,
        expire_at=created.expire_at,
        subscription_url_ciphertext=_fernet().encrypt(created.subscription_url.encode()).decode(),
    )
    db.add(account)
    tenant.quota_bytes -= required_bytes
    if total_price > 0:
        wallet.balance -= total_price
        db.add(LedgerEntry(
            tenant_id=actor.tenant_id,
            amount=-total_price,
            balance_after=wallet.balance,
            entry_type="debit",
            reference=reference,
            description=f"VPN account {data.username}: {data.traffic_gb} GB",
        ))
    db.add(AuditEvent(actor_role=actor.role, action="vpn_user.created", tenant_id=actor.tenant_id, target_id=account.id))
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        try:
            await service.delete_user(user_id=created.id)
        except Exception:
            # Reconciliation is required if the upstream cleanup also fails.
            pass
        raise HTTPException(409, "Account transaction conflicted; upstream cleanup was attempted") from exc
    except Exception as exc:
        await db.rollback()
        try:
            await service.delete_user(user_id=created.id)
        except Exception:
            pass
        raise HTTPException(500, "Local account commit failed; upstream cleanup was attempted") from exc
    return {
        "id": account.id,
        "username": account.username,
        "traffic_gb": data.traffic_gb,
        "expire_days": data.expire_days,
        "price": str(total_price),
        "wallet_balance": str(wallet.balance),
        "subscription_url": created.subscription_url,
    }

@router.get("/reseller/users", tags=["reseller"])
async def list_vpn_users(db: DB, actor: Annotated[Principal, Depends(tenant_only)]):
    rows = (await db.scalars(select(VPNAccount).where(
        VPNAccount.tenant_id == actor.tenant_id
    ).order_by(VPNAccount.created_at.desc()))).all()
    return [{
        "id": row.id,
        "username": row.username,
        "pg_user_id": row.pg_user_id,
        "data_limit_bytes": row.data_limit_bytes,
        "expire_at": row.expire_at,
    } for row in rows]


@router.get("/reseller/users/{username}/subscription", tags=["reseller"])
async def get_vpn_subscription(username: str, db: DB, actor: Annotated[Principal, Depends(tenant_only)]):
    account = await db.scalar(select(VPNAccount).where(
        VPNAccount.tenant_id == actor.tenant_id,
        VPNAccount.username == username,
    ))
    if account is None or not account.subscription_url_ciphertext:
        raise HTTPException(404, "Subscription not found")
    try:
        subscription_url = _fernet().decrypt(account.subscription_url_ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise HTTPException(500, "Stored subscription data could not be decrypted") from exc
    return {"username": account.username, "subscription_url": subscription_url}


@router.get("/reseller/me", tags=["reseller"])
async def reseller_me(db: DB, actor: Annotated[Principal, Depends(tenant_only)]):
    tenant = await db.get(Tenant, actor.tenant_id)
    if tenant is None or tenant.status != "active":
        raise HTTPException(403, "Tenant is unavailable")
    wallet = await db.scalar(select(Wallet).where(Wallet.tenant_id == actor.tenant_id))
    return {"tenant": {"id": tenant.id, "slug": tenant.slug, "name": tenant.name, "brand_name": tenant.brand_name or tenant.name, "brand_color": tenant.brand_color, "logo_url": tenant.logo_url, "status": tenant.status, "quota_bytes": tenant.quota_bytes, "price_per_gb": str(tenant.price_per_gb)}, "wallet_balance": str(wallet.balance if wallet else 0)}


@router.post("/reseller/customers", tags=["reseller"])
async def create_customer(data: CustomerCreate, db: DB, actor: Annotated[Principal, Depends(tenant_only)]):
    tenant = await db.get(Tenant, actor.tenant_id)
    if tenant is None or tenant.status != "active":
        raise HTTPException(403, "Tenant is unavailable")
    customer = Customer(tenant_id=actor.tenant_id, telegram_id=data.telegram_id, display_name=data.display_name)
    db.add(customer)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Customer already exists in this tenant")
    await db.refresh(customer)
    return {"id": customer.id, "telegram_id": customer.telegram_id, "display_name": customer.display_name}


@router.get("/reseller/customers", tags=["reseller"])
async def list_customers(db: DB, actor: Annotated[Principal, Depends(tenant_only)]):
    rows = (await db.scalars(select(Customer).where(Customer.tenant_id == actor.tenant_id).order_by(Customer.created_at.desc()))).all()
    return [{"id": x.id, "telegram_id": x.telegram_id, "display_name": x.display_name} for x in rows]
