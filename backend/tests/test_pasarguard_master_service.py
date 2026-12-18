from types import SimpleNamespace

import pytest

from app.integrations.pasarguard import master_service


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
