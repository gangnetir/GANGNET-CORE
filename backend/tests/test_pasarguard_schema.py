import pytest
from pydantic import ValidationError

from app.schemas import TenantPasarGuardProvision


def test_provision_schema_accepts_username_and_inbound_tags():
    payload = TenantPasarGuardProvision(
        admin_username="reseller_alpha",
        inbound_tags=["VLESS TCP"],
    )
    assert payload.admin_username == "reseller_alpha"
    assert payload.inbound_tags == ["VLESS TCP"]


@pytest.mark.parametrize("username", ["ab", "bad name", "a" * 49])
def test_provision_schema_rejects_invalid_admin_usernames(username):
    with pytest.raises(ValidationError):
        TenantPasarGuardProvision(admin_username=username, inbound_tags=["VLESS TCP"])


def test_provision_schema_requires_at_least_one_inbound():
    with pytest.raises(ValidationError):
        TenantPasarGuardProvision(admin_username="reseller_alpha", inbound_tags=[])
