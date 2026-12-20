from app.core.auth import create_access_token, decode_access_token, hash_password, verify_password


def test_password_hash_round_trip():
    hashed = hash_password("A-long-test-password-123!")
    assert hashed != "A-long-test-password-123!"
    assert verify_password("A-long-test-password-123!", hashed)
    assert not verify_password("wrong-password", hashed)


def test_missing_password_hash_is_never_valid():
    assert not verify_password("anything", None)
    assert not verify_password("anything", "")


def test_access_token_claims():
    token = create_access_token("bot:test", "reseller", "tenant-123")
    claims = decode_access_token(token)
    assert claims["sub"] == "bot:test"
    assert claims["role"] == "reseller"
    assert claims["tenant_id"] == "tenant-123"
