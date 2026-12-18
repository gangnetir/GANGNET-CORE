from __future__ import annotations

from dataclasses import dataclass

from pasarguard import PasarguardAPI, Tools, UserCreate, UserStatus


@dataclass(frozen=True)
class CreatedVPNUser:
    id: int
    username: str
    subscription_url: str
    data_limit_bytes: int
    expire_at: int


class TenantPasarGuardService:
    """Uses the reseller's own restricted PasarGuard admin account, never the owner token."""

    def __init__(self, base_url: str, username: str, password: str, timeout: float = 20.0):
        self.base_url = base_url
        self.username = username
        self.password = password
        self.timeout = timeout

    async def create_user(self, *, username: str, traffic_gb: int, expire_days: int, note: str = "") -> CreatedVPNUser:
        async with PasarguardAPI(base_url=self.base_url, verify=True, timeout=self.timeout) as api:
            token = await api.get_token(username=self.username, password=self.password)
            user = await api.create_user_in_all_groups(
                UserCreate(
                    username=username,
                    data_limit=Tools.gb(traffic_gb),
                    expire=Tools.days(expire_days),
                    status=UserStatus.ACTIVE,
                    note=note or "Created by GANGNET CORE",
                ),
                token=token.access_token,
            )
        if not user.subscription_url:
            raise RuntimeError("PasarGuard did not return a subscription URL")
        return CreatedVPNUser(
            id=int(user.id),
            username=user.username,
            subscription_url=user.subscription_url,
            data_limit_bytes=Tools.gb(traffic_gb),
            expire_at=Tools.days(expire_days),
        )


    async def delete_user(self, *, username: str) -> None:
        async with PasarguardAPI(base_url=self.base_url, verify=True, timeout=self.timeout) as api:
            token = await api.get_token(username=self.username, password=self.password)
            await api.remove_user(username=username, token=token.access_token)
