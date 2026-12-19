from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class ActorRole(StrEnum):
    MASTER = "master"
    RESELLER_BOT = "reseller_bot"


@dataclass(frozen=True)
class Actor:
    role: ActorRole
    tenant_id: UUID | None = None


def require_master(actor: Actor) -> None:
    if actor.role is not ActorRole.MASTER:
        raise PermissionError("Master privileges are required")


def require_tenant(actor: Actor, requested_tenant_id: UUID) -> UUID:
    """Resolve tenant access from authenticated actor, never caller-supplied scope."""
    if actor.role is ActorRole.MASTER:
        return requested_tenant_id
    if actor.tenant_id is None or actor.tenant_id != requested_tenant_id:
        raise PermissionError("Cross-tenant access is forbidden")
    return actor.tenant_id
