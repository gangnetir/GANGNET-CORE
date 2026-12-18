from types import SimpleNamespace

import pytest

from app.integrations.pasarguard import master_service


class FakeAPI:
    def __init__(self, **kwargs):
        assert kwargs["api_key"] == "test-api-key"
        assert kwargs["verify"] is True

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get_current_admin(self):
        return SimpleNamespace(username="gangnet-owner", is_sudo=True)


@pytest.mark.asyncio
async def test_master_service_uses_api_key_and_reports_connection(monkeypatch):
    monkeypatch.setattr(master_service, "PasarguardAPI", FakeAPI)
    service = master_service.MasterPasarGuardService(
        base_url="https://panel.example.test",
        api_key="test-api-key",
    )
    result = await service.verify_connection()
    assert result.panel_version == "5.6.0"
    assert result.admin_username == "gangnet-owner"
    assert result.is_sudo is True
