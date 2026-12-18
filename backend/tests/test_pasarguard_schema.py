from app.schemas import PasarGuardAdminLink


def test_pasarguard_admin_link_requires_explicit_scope_confirmation():
    payload = PasarGuardAdminLink(
        admin_id=12,
        admin_username="reseller_alpha",
        admin_password="A-secure-test-password",
        role_id=3,
        group_id=7,
    )
    assert payload.scope_verified is False


def test_pasarguard_admin_link_accepts_scope_confirmation():
    payload = PasarGuardAdminLink(
        admin_id=12,
        admin_username="reseller_alpha",
        admin_password="A-secure-test-password",
        role_id=3,
        group_id=7,
        scope_verified=True,
    )
    assert payload.scope_verified is True
