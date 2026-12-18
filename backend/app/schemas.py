from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginIn(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=10, max_length=200)


class BotLogin(BaseModel):
    bot_token: str = Field(min_length=30, max_length=200)


class BotRegister(BaseModel):
    bot_token: str = Field(min_length=30, max_length=200)
    allowed_telegram_ids: list[str] = Field(min_length=1, max_length=20)

    @field_validator("allowed_telegram_ids")
    @classmethod
    def validate_telegram_ids(cls, value: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(item.strip() for item in value))
        if not cleaned or any(not item.isdigit() or not 5 <= len(item) <= 15 for item in cleaned):
            raise ValueError("Telegram user IDs must be numeric and 5 to 15 digits")
        return cleaned


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TenantCreate(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")
    name: str = Field(min_length=2, max_length=120)
    brand_name: str | None = Field(default=None, max_length=120)
    brand_color: str = Field(default="#0B1220", pattern=r"^#[0-9A-Fa-f]{6}$")
    logo_url: str | None = Field(default=None, max_length=512)
    quota_bytes: int = Field(ge=0)
    price_per_gb: Decimal = Field(default=Decimal("0"), ge=0, le=Decimal("1000000000"))


class TenantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    slug: str
    name: str
    brand_name: str | None = None
    brand_color: str
    logo_url: str | None = None
    status: str
    quota_bytes: int
    price_per_gb: Decimal
    pg_admin_id: int | None = None
    pg_admin_username: str | None = None
    pg_role_id: int | None = None
    pg_group_id: int | None = None


class WalletCredit(BaseModel):
    amount: Decimal = Field(gt=0, le=Decimal("1000000000"))
    reference: str = Field(min_length=8, max_length=128)
    description: str = Field(default="", max_length=240)


class WalletDebit(BaseModel):
    amount: Decimal = Field(gt=0, le=Decimal("1000000000"))
    reference: str = Field(min_length=8, max_length=128)
    description: str = Field(default="", max_length=240)


class TenantPasarGuardProvision(BaseModel):
    admin_username: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,48}$")
    inbound_tags: list[str] = Field(min_length=1, max_length=30)


class TenantBrandUpdate(BaseModel):
    brand_name: str = Field(min_length=2, max_length=120)
    brand_color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    logo_url: str | None = Field(default=None, max_length=512)


class TenantPricingUpdate(BaseModel):
    price_per_gb: Decimal = Field(ge=0, le=Decimal("1000000000"))


class TenantStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(active|suspended)$")


class CustomerCreate(BaseModel):
    telegram_id: str = Field(min_length=1, max_length=32)
    display_name: str = Field(default="", max_length=120)


class VPNUserCreate(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,48}$")
    traffic_gb: int = Field(ge=1, le=5000)
    expire_days: int = Field(ge=1, le=3650)
    note: str = Field(default="", max_length=240)
