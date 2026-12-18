from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import Principal, master_only, tenant_only
from app.core.auth import create_access_token
from app.core.config import get_settings
from app.db import get_db
from app.models import AuditEvent, Customer, LedgerEntry, Tenant, Wallet
from app.schemas import CustomerCreate, LoginIn, TenantCreate, TenantOut, TokenOut, WalletCredit

router = APIRouter()
DB = Annotated[AsyncSession, Depends(get_db)]


@router.post("/auth/master", response_model=TokenOut, tags=["auth"])
async def master_login(data: LoginIn):
    settings = get_settings()
    if not settings.master_username or not settings.master_password_hash:
        raise HTTPException(503, "Master credentials are not configured")
    from app.core.auth import verify_password
    if data.username != settings.master_username or not verify_password(data.password, settings.master_password_hash):
        raise HTTPException(401, "Invalid credentials")
    return TokenOut(access_token=create_access_token(data.username, "master"))


@router.post("/master/tenants", response_model=TenantOut, tags=["master"])
async def create_tenant(data: TenantCreate, db: DB, actor: Annotated[Principal, Depends(master_only)]):
    tenant = Tenant(slug=data.slug, name=data.name, quota_bytes=data.quota_bytes)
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


@router.get("/master/tenants", tags=["master"])
async def list_tenants(db: DB, actor: Annotated[Principal, Depends(master_only)]):
    rows = (await db.scalars(select(Tenant).order_by(Tenant.created_at.desc()))).all()
    return rows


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


@router.get("/reseller/me", tags=["reseller"])
async def reseller_me(db: DB, actor: Annotated[Principal, Depends(tenant_only)]):
    tenant = await db.get(Tenant, actor.tenant_id)
    if tenant is None or tenant.status != "active":
        raise HTTPException(403, "Tenant is unavailable")
    wallet = await db.scalar(select(Wallet).where(Wallet.tenant_id == actor.tenant_id))
    return {"tenant": TenantOut.model_validate(tenant, from_attributes=True), "wallet_balance": str(wallet.balance if wallet else 0)}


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
