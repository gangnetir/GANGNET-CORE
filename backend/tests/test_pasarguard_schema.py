import pytest
from pydantic import ValidationError

from app.schemas import PasarGuardAdminLink


def test_pasarguard_admin_link_accepts_positive_ids_and_secure_password():
    payload = PasarGuardAdminLink(
        admin_id=12,
        admin_username="reseller_alpha",
        admin_password="A-secure-test-password",
        role_id=3,
        group_id=7,
    )
    assert payload.admin_id == 12
    assert payload.group_id == 7


@pytest.mark.parametrize("field", ["admin_id", "role_id", "group_id"])
def test_pasarguard_admin_link_rejects_non_positive_ids(field):
    values = {
        "admin_id": 12,
        "admin_username": "reseller_alpha",
        "admin_password": "A-secure-test-password",
        "role_id": 3,
        "group_id": 7,
    }
    values[field] = 0
    with pytest.raises(ValidationError):
        PasarGuardAdminLink(**values)
