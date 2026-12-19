from types import SimpleNamespace

import pytest

from app.integrations.pasarguard import tenant_service


class FakeAPI:
    instances = []

    def __init__(self, **kwargs):
        self.created_payload = None
        self.removed_ids = []
        self.__class__.instances.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get_token(self, **kwargs):
        return SimpleNamespace(access_token="reseller-jwt")

    async def create_user(self, user, token=None):
        self.created_payload = user
        return SimpleNamespace(
            id=91,
            username=user.username,
            subscription_url="https://sub.example.test/s/opaque",
            group_ids=user.group_ids,
        )

    async def remove_user_by_id(self, user_id, token=None):
        self.removed_ids.append(user_id)


@pytest.mark.asyncio
async def test_user_creation_uses_only_the_tenant_group(monkeypatch):
    FakeAPI.instances.clear()
    monkeypatch.setattr(tenant_service, "PasarguardAPI", FakeAPI)
    service = tenant_service.TenantPasarGuardService(
        base_url="https://panel.example.test",
        username="reseller_a",
        password="test-password",
    )
    created = await service.create_user(
        username="customer_001",
        traffic_gb=10,
        expire_days=30,
        group_id=17,
    )
    api = FakeAPI.instances[-1]
    assert api.created_payload.group_ids == [17]
    assert created.id == 91


@pytest.mark.asyncio
async def test_user_creation_fails_closed_if_panel_returns_wrong_group(monkeypatch):
    class WrongGroupAPI(FakeAPI):
        async def create_user(self, user, token=None):
            return SimpleNamespace(
                id=92,
                username=user.username,
                subscription_url="https://sub.example.test/s/opaque",
                group_ids=[999],
            )

    monkeypatch.setattr(tenant_service, "PasarguardAPI", WrongGroupAPI)
    service = tenant_service.TenantPasarGuardService(
        base_url="https://panel.example.test",
        username="reseller_a",
        password="test-password",
    )
    with pytest.raises(RuntimeError, match="exact tenant group"):
        await service.create_user(
            username="customer_002",
            traffic_gb=10,
            expire_days=30,
            group_id=17,
        )
    assert WrongGroupAPI.instances[-1].removed_ids == [92]


@pytest.mark.asyncio
async def test_user_without_subscription_url_is_removed_from_panel(monkeypatch):
    class MissingSubscriptionAPI(FakeAPI):
        async def create_user(self, user, token=None):
            return SimpleNamespace(
                id=93,
                username=user.username,
                subscription_url="",
                group_ids=user.group_ids,
            )

    MissingSubscriptionAPI.instances.clear()
    monkeypatch.setattr(tenant_service, "PasarguardAPI", MissingSubscriptionAPI)
    service = tenant_service.TenantPasarGuardService(
        base_url="https://panel.example.test",
        username="reseller_a",
        password="test-password",
    )
    with pytest.raises(RuntimeError, match="created user was removed"):
        await service.create_user(
            username="customer_003",
            traffic_gb=10,
            expire_days=30,
            group_id=17,
        )
    assert MissingSubscriptionAPI.instances[-1].removed_ids == [93]
