from uuid import uuid4

import pytest

from app.tenancy.access import Actor, ActorRole, require_master, require_tenant


def test_reseller_can_access_only_own_tenant():
    own, other = uuid4(), uuid4()
    actor = Actor(role=ActorRole.RESELLER_BOT, tenant_id=own)
    assert require_tenant(actor, own) == own
    with pytest.raises(PermissionError, match="Cross-tenant"):
        require_tenant(actor, other)


def test_only_master_can_use_master_operation():
    master = Actor(role=ActorRole.MASTER)
    reseller = Actor(role=ActorRole.RESELLER_BOT, tenant_id=uuid4())
    require_master(master)
    with pytest.raises(PermissionError):
        require_master(reseller)
