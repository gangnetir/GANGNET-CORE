"""Non-interactive, secret-safe PasarGuard connectivity check for the installer."""
import asyncio
import sys

from app.core.config import get_settings
from app.integrations.pasarguard.master_service import MasterPasarGuardService


async def main() -> int:
    settings = get_settings()
    if not settings.pasarguard_base_url or not settings.pasarguard_api_key:
        print("ERROR: PASARGUARD_BASE_URL or PASARGUARD_API_KEY is missing.", file=sys.stderr)
        return 2
    try:
        result = await MasterPasarGuardService(
            base_url=settings.pasarguard_base_url,
            api_key=settings.pasarguard_api_key,
            timeout=settings.pasarguard_timeout_seconds,
        ).verify_connection()
    except Exception:
        print("ERROR: PasarGuard connection check failed. Verify URL, API key, TLS and API-key permissions.", file=sys.stderr)
        return 1
    if not result.is_sudo:
        print("ERROR: The configured PasarGuard API key must belong to a sudo administrator.", file=sys.stderr)
        return 1
    print("PasarGuard connection: OK")
    print(f"OpenAPI version: {result.panel_version}")
    print(f"Admin username: {result.admin_username}")
    print(f"Admin is sudo: {result.is_sudo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
