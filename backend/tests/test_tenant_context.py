from uuid import uuid4

import pytest

from app.tenancy.context import get_tenant_id, reset_tenant_id, set_tenant_id


def test_tenant_context_is_scoped_and_reset():
    tenant_id = uuid4()
    token = set_tenant_id(tenant_id)
    try:
        assert get_tenant_id() == tenant_id
    finally:
        reset_tenant_id(token)


def test_missing_tenant_context_fails_closed():
    with pytest.raises(RuntimeError, match="Tenant context is not established"):
        get_tenant_id()
