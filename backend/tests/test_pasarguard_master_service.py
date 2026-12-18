from types import SimpleNamespace

import pytest

from app.integrations.pasarguard import master_service


def safe_role_permissions():
    own = 1
    return SimpleNamespace(
        users=SimpleNamespace(
            create=own, read=own, read_simple=own, update=own, delete=own,
            reset_usage=own, revoke_sub=own, activate_next_plan=own, set_owner=False,
        ),
        admins=SimpleNamespace(create=False, read=False, read_simple=False, update=False, delete=False),
        nodes=SimpleNamespace(create=False, read=False, read_simple=False, update=False, delete=False),
        groups=SimpleNamespace(create=False, read=False, read_simple=False, update=False, delete=False),
        hosts=SimpleNamespace(create=False, read=False, update=False),
        templates=SimpleNamespace(create=False, read=False, read_simple=False, update=False, delete=False),
        client_templates=SimpleNamespace(create=False, read=False, read_simple=False, update=False, delete=False),
        cores=SimpleNamespace(create=False, read=False, read_simple=False, update=False, delete=False),
        settings=SimpleNamespace(read=False, read_general=False, update=False),
        system=SimpleNamespace(read=False),
        hwids=SimpleNamespace(read=False, delete=False),
        admin_roles=SimpleNamespace(create=False, read=False, read_simple=False, update=False, delete=False),
        api_keys=SimpleNamespace(create=False, read=False, read_simple=False, update=False, delete=False),
    )


class FakeAPI:
    calls = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.__class__.calls.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get_current_admin(self, token=None):
        if token:
            return SimpleNamespace(
                id=41,
                username="reseller_a",
                role=SimpleNamespace(id=7),
            )
        return SimpleNamespace(username="gangnet-owner", is_sudo=True)

    async def get_admins(self, **kwargs):
        return SimpleNamespace(admins=[
            SimpleNamespace(
                id=41, username="reseller_a", is_disabled=False,
                is_limited=False, role=SimpleNamespace(id=7),
            )
        ])

    async def get_role(self, role_id):
        return SimpleNamespace(
            id=role_id, is_owner=False,
            access=SimpleNamespace(allowed_group_ids=[9]),
            permissions=safe_role_permissions(),
        )

    async def get_token(self, username, password):
        assert username == "reseller_a"
        assert password == "reseller-password"
        return SimpleNamespace(access_token="reseller-jwt")


@pytest.mark.asyncio
async def test_master_service_uses_api_key_and_reports_connection(monkeypatch):
    FakeAPI.calls.clear()
    monkeypatch.setattr(master_service, "PasarguardAPI", FakeAPI)
    service = master_service.MasterPasarGuardService(
        base_url="https://panel.example.test",
        api_key="test-api-key",
    )
    result = await service.verify_connection()
    assert result.panel_version == "5.6.0"
    assert result.admin_username == "gangnet-owner"
    assert result.is_sudo is True
    assert FakeAPI.calls[-1].kwargs["api_key"] == "test-api-key"


@pytest.mark.asyncio
async def test_reseller_scope_is_verified_server_side(monkeypatch):
    FakeAPI.calls.clear()
    monkeypatch.setattr(master_service, "PasarguardAPI", FakeAPI)
    service = master_service.MasterPasarGuardService(
        base_url="https://panel.example.test",
        api_key="test-api-key",
    )
    await service.verify_reseller_admin(
        admin_id=41,
        admin_username="reseller_a",
        admin_password="reseller-password",
        role_id=7,
        group_id=9,
    )
    assert len(FakeAPI.calls) == 2
    assert FakeAPI.calls[0].kwargs["api_key"] == "test-api-key"
    assert "api_key" not in FakeAPI.calls[1].kwargs


@pytest.mark.asyncio
async def test_reseller_scope_rejects_role_with_extra_groups(monkeypatch):
    class UnsafeRoleAPI(FakeAPI):
        async def get_role(self, role_id):
            return SimpleNamespace(
                id=role_id, is_owner=False,
                access=SimpleNamespace(allowed_group_ids=[9, 10]),
            )

    monkeypatch.setattr(master_service, "PasarguardAPI", UnsafeRoleAPI)
    service = master_service.MasterPasarGuardService(
        base_url="https://panel.example.test",
        api_key="test-api-key",
    )
    with pytest.raises(ValueError, match="exactly the assigned tenant group"):
        await service.verify_reseller_admin(
            admin_id=41,
            admin_username="reseller_a",
            admin_password="reseller-password",
            role_id=7,
            group_id=9,
        )


class ProvisioningFakeAPI:
    instances = []
    wrong_group = False

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.created_group = None
        self.created_role = None
        self.created_admin = None
        self.removed = []
        self.__class__.instances.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get_current_admin(self, token=None):
        if token:
            return SimpleNamespace(id=51, username="reseller_alpha", role=SimpleNamespace(id=62))
        return SimpleNamespace(username="gangnet-owner", is_sudo=True)

    async def get_inbounds(self):
        return ["VLESS TCP", "VMess TCP"]

    async def create_group(self, group):
        self.created_group = group
        return SimpleNamespace(id=73)

    async def create_role(self, role):
        self.created_role = role
        return SimpleNamespace(id=62)

    async def create_admin(self, admin):
        self.created_admin = admin
        return SimpleNamespace(id=51)

    async def get_admins(self, **kwargs):
        return SimpleNamespace(admins=[
            SimpleNamespace(
                id=51, username="reseller_alpha", is_disabled=False,
                is_limited=False, role=SimpleNamespace(id=62),
            )
        ])

    async def get_role(self, role_id):
        groups = [73, 999] if self.__class__.wrong_group else [73]
        return SimpleNamespace(
            id=role_id, is_owner=False,
            access=SimpleNamespace(allowed_group_ids=groups),
            permissions=safe_role_permissions(),
        )

    async def get_token(self, username, password):
        assert username == "reseller_alpha"
        assert password
        return SimpleNamespace(access_token="reseller-jwt")

    async def remove_admin_by_id(self, admin_id):
        self.removed.append(("admin", admin_id))

    async def delete_role(self, role_id):
        self.removed.append(("role", role_id))

    async def remove_group(self, group_id):
        self.removed.append(("group", group_id))


@pytest.mark.asyncio
async def test_provisioner_creates_least_privilege_admin_and_group(monkeypatch):
    ProvisioningFakeAPI.instances.clear()
    ProvisioningFakeAPI.wrong_group = False
    monkeypatch.setattr(master_service, "PasarguardAPI", ProvisioningFakeAPI)
    service = master_service.MasterPasarGuardService(
        base_url="https://panel.example.test",
        api_key="test-api-key",
    )
    result = await service.provision_reseller_admin(
        tenant_slug="alpha",
        admin_username="reseller_alpha",
        quota_bytes=100 * 1024**3,
        inbound_tags=["VLESS TCP"],
    )
    assert result.admin_id == 51
    assert result.role_id == 62
    assert result.group_id == 73
    assert result.admin_password
    master_api = ProvisioningFakeAPI.instances[0]
    assert master_api.created_group.inbound_tags == ["VLESS TCP"]
    assert master_api.created_role.access.allowed_group_ids == [73]
    assert master_api.created_role.permissions.users.create.value == 1
    assert master_api.created_role.permissions.admins.create is False
    assert master_api.created_admin.data_limit == 100 * 1024**3


@pytest.mark.asyncio
async def test_provisioner_rolls_back_remote_resources_when_scope_is_unsafe(monkeypatch):
    ProvisioningFakeAPI.instances.clear()
    ProvisioningFakeAPI.wrong_group = True
    monkeypatch.setattr(master_service, "PasarguardAPI", ProvisioningFakeAPI)
    service = master_service.MasterPasarGuardService(
        base_url="https://panel.example.test",
        api_key="test-api-key",
    )
    with pytest.raises(ValueError, match="exactly the assigned tenant group"):
        await service.provision_reseller_admin(
            tenant_slug="alpha",
            admin_username="reseller_alpha",
            quota_bytes=100 * 1024**3,
            inbound_tags=["VLESS TCP"],
        )
    cleanup_api = ProvisioningFakeAPI.instances[0]
    assert ("admin", 51) in cleanup_api.removed
    assert ("role", 62) in cleanup_api.removed
    assert ("group", 73) in cleanup_api.removed


@pytest.mark.asyncio
async def test_provisioner_rejects_unknown_inbound_before_creating_resources(monkeypatch):
    ProvisioningFakeAPI.instances.clear()
    monkeypatch.setattr(master_service, "PasarguardAPI", ProvisioningFakeAPI)

    class UnknownInboundAPI(ProvisioningFakeAPI):
        async def get_inbounds(self):
            return ["VLESS TCP"]

    monkeypatch.setattr(master_service, "PasarguardAPI", UnknownInboundAPI)
    service = master_service.MasterPasarGuardService(
        base_url="https://panel.example.test",
        api_key="test-api-key",
    )
    with pytest.raises(ValueError, match="inbound tags"):
        await service.provision_reseller_admin(
            tenant_slug="alpha",
            admin_username="reseller_alpha",
            quota_bytes=100 * 1024**3,
            inbound_tags=["NOT-A-REAL-INBOUND"],
        )
    assert UnknownInboundAPI.instances[0].created_group is None


@pytest.mark.asyncio
async def test_reseller_scope_rejects_role_with_admin_management_permissions(monkeypatch):
    class UnsafePermissionsAPI(FakeAPI):
        async def get_role(self, role_id):
            permissions = safe_role_permissions()
            permissions.admins.create = True
            return SimpleNamespace(
                id=role_id, is_owner=False,
                access=SimpleNamespace(allowed_group_ids=[9]),
                permissions=permissions,
            )

    monkeypatch.setattr(master_service, "PasarguardAPI", UnsafePermissionsAPI)
    service = master_service.MasterPasarGuardService(
        base_url="https://panel.example.test",
        api_key="test-api-key",
    )
    with pytest.raises(ValueError, match="forbidden admins permissions"):
        await service.verify_reseller_admin(
            admin_id=41,
            admin_username="reseller_a",
            admin_password="reseller-password",
            role_id=7,
            group_id=9,
        )
