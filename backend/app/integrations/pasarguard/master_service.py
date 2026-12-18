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
