from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.auth import decode_access_token

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    subject: str
    role: str
    tenant_id: str | None


async def current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        claims = decode_access_token(credentials.credentials)
        return Principal(claims["sub"], claims["role"], claims.get("tenant_id"))
    except (jwt.InvalidTokenError, KeyError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")


async def master_only(p: Annotated[Principal, Depends(current_principal)]) -> Principal:
    if p.role != "master":
        raise HTTPException(status_code=403, detail="Master role required")
    return p


async def tenant_only(p: Annotated[Principal, Depends(current_principal)]) -> Principal:
    if p.role != "reseller" or not p.tenant_id:
        raise HTTPException(status_code=403, detail="Reseller identity required")
    return p
