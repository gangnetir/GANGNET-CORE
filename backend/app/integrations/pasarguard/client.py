from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx


class PasarGuardError(RuntimeError):
    """Base exception for upstream PasarGuard failures."""


class PasarGuardConfigurationError(PasarGuardError):
    """Raised when required upstream configuration is missing."""


@dataclass(frozen=True)
class PasarGuardConfig:
    base_url: str
    username: str
    password: str
    timeout_seconds: float = 15.0

    def normalized_base_url(self) -> str:
        return self.base_url.rstrip("/")


class PasarGuardClient:
    """Small HTTP boundary for the central PasarGuard instance.

    Endpoint paths are intentionally not hard-coded here: they must be verified
    against the exact deployed PasarGuard API version before enabling operations.
    """

    def __init__(self, config: PasarGuardConfig):
        if not all((config.base_url, config.username, config.password)):
            raise PasarGuardConfigurationError("PasarGuard credentials are incomplete")
        self._config = config
        self._client = httpx.AsyncClient(
            base_url=config.normalized_base_url(),
            timeout=config.timeout_seconds,
            follow_redirects=False,
        )

    async def request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            response = await self._client.request(
                method, path, headers=headers, json=json
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise PasarGuardError(
                f"PasarGuard returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise PasarGuardError("Could not reach the PasarGuard service") from exc

        if not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise PasarGuardError("PasarGuard returned a non-JSON response") from exc

    async def aclose(self) -> None:
        await self._client.aclose()
