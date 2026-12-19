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


from app.schemas import BotRegister


def test_reseller_bot_requires_numeric_operator_allowlist():
    payload = BotRegister(
        bot_token="x" * 40,
        allowed_telegram_ids=["123456789", "987654321"],
    )
    assert payload.allowed_telegram_ids == ["123456789", "987654321"]


@pytest.mark.parametrize("ids", [[], ["abc123"], ["1234"], ["12345678901234567"]])
def test_reseller_bot_rejects_invalid_operator_allowlist(ids):
    with pytest.raises(ValidationError):
        BotRegister(bot_token="x" * 40, allowed_telegram_ids=ids)
