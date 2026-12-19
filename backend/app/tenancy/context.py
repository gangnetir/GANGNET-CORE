from contextvars import ContextVar
from uuid import UUID

_current_tenant_id: ContextVar[UUID | None] = ContextVar("current_tenant_id", default=None)


def set_tenant_id(tenant_id: UUID):
    return _current_tenant_id.set(tenant_id)


def reset_tenant_id(token) -> None:
    _current_tenant_id.reset(token)


def get_tenant_id() -> UUID:
    tenant_id = _current_tenant_id.get()
    if tenant_id is None:
        raise RuntimeError("Tenant context is not established for this request")
    return tenant_id
