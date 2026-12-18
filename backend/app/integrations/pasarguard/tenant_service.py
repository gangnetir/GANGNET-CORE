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
    """Uses only the reseller's restricted PasarGuard admin and its assigned group."""

    def __init__(self, base_url: str, username: str, password: str, timeout: float = 20.0):
        self.base_url = base_url
        self.username = username
        self.password = password
        self.timeout = timeout

    async def create_user(
        self,
        *,
        username: str,
        traffic_gb: int,
        expire_days: int,
        group_id: int,
        note: str = "",
    ) -> CreatedVPNUser:
        if group_id <= 0:
            raise ValueError("A tenant-specific PasarGuard group is required")

        async with PasarguardAPI(base_url=self.base_url, verify=True, timeout=self.timeout) as api:
            token = await api.get_token(username=self.username, password=self.password)
            user = await api.create_user(
                UserCreate(
                    username=username,
                    data_limit=Tools.gb(traffic_gb),
                    expire=Tools.days(expire_days),
                    status=UserStatus.ACTIVE,
                    group_ids=[group_id],
                    note=note or "Created by GANGNET CORE",
                ),
                token=token.access_token,
            )

            # Fail closed if the panel response does not confirm the tenant boundary.
            actual_group_ids = set(user.group_ids or [])
            if actual_group_ids != {group_id}:
                try:
                    await api.remove_user_by_id(int(user.id), token=token.access_token)
                finally:
                    raise RuntimeError("PasarGuard did not confirm the exact tenant group assignment")

        if not user.subscription_url:
            try:
                await self.delete_user(user_id=int(user.id))
            except Exception as exc:
                raise RuntimeError(
                    "PasarGuard created a user without a subscription URL and cleanup failed"
                ) from exc
            raise RuntimeError("PasarGuard did not return a subscription URL; created user was removed")
        return CreatedVPNUser(
            id=int(user.id),
            username=user.username,
            subscription_url=user.subscription_url,
            data_limit_bytes=Tools.gb(traffic_gb),
            expire_at=Tools.days(expire_days),
        )

    async def delete_user(self, *, user_id: int) -> None:
        if user_id <= 0:
            raise ValueError("A valid PasarGuard user ID is required")
        async with PasarguardAPI(base_url=self.base_url, verify=True, timeout=self.timeout) as api:
            token = await api.get_token(username=self.username, password=self.password)
            await api.remove_user_by_id(user_id, token=token.access_token)
