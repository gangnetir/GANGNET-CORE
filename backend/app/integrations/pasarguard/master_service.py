from __future__ import annotations

from dataclasses import dataclass

from pasarguard import OPENAPI_VERSION, PasarguardAPI


@dataclass(frozen=True)
class PasarGuardConnection:
    panel_version: str
    admin_username: str
    is_sudo: bool


class MasterPasarGuardService:
    """Uses the central API key only inside the backend; never returns or logs it."""

    def __init__(self, base_url: str, api_key: str, timeout: float = 15.0):
        if not base_url or not api_key:
            raise ValueError("PasarGuard base URL and API key are required")
        self.base_url = base_url
        self.api_key = api_key
        self.timeout = timeout

    async def verify_connection(self) -> PasarGuardConnection:
        async with PasarguardAPI(
            base_url=self.base_url,
            api_key=self.api_key,
            verify=True,
            timeout=self.timeout,
        ) as api:
            admin = await api.get_current_admin()
        return PasarGuardConnection(
            panel_version=OPENAPI_VERSION,
            admin_username=admin.username,
            is_sudo=bool(admin.is_sudo),
        )

    async def verify_reseller_admin(
        self, *, admin_id: int, admin_username: str, admin_password: str,
        role_id: int, group_id: int,
    ) -> None:
        """Verify the linked credentials and the exact server-side role/group boundary."""
        if min(admin_id, role_id, group_id) <= 0:
            raise ValueError("PasarGuard IDs must be positive")

        async with PasarguardAPI(
            base_url=self.base_url, api_key=self.api_key,
            verify=True, timeout=self.timeout,
        ) as master_api:
            page = await master_api.get_admins(ids=[admin_id], limit=1)
            matches = [item for item in page.admins if item.id == admin_id]
            if len(matches) != 1:
                raise ValueError("PasarGuard admin ID was not found uniquely")
            admin = matches[0]
            if admin.username != admin_username or admin.is_disabled or admin.is_limited:
                raise ValueError("PasarGuard reseller admin identity or status is invalid")
            if admin.role is None or admin.role.id != role_id:
                raise ValueError("PasarGuard reseller admin is not assigned to the requested role")

            role = await master_api.get_role(role_id=role_id)
            if role.id != role_id or role.is_owner:
                raise ValueError("PasarGuard reseller role is invalid or has owner privileges")
            allowed_groups = list((role.access.allowed_group_ids if role.access else None) or [])
            if allowed_groups != [group_id]:
                raise ValueError("PasarGuard role must be restricted to exactly the assigned tenant group")

        # Verify that the supplied reseller password authenticates as that exact admin.
        async with PasarguardAPI(
            base_url=self.base_url, verify=True, timeout=self.timeout,
        ) as reseller_api:
            token = await reseller_api.get_token(username=admin_username, password=admin_password)
            identity = await reseller_api.get_current_admin(token=token.access_token)
            if identity.id != admin_id or identity.username != admin_username:
                raise ValueError("Reseller credentials do not authenticate as the linked admin")
            if identity.role is None or identity.role.id != role_id:
                raise ValueError("Reseller credentials resolve to a different role")
