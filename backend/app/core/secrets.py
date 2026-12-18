from cryptography.fernet import Fernet

from app.core.config import get_settings


def generate_fernet_key() -> str:
    """Generate once, store in secret manager, and never rotate without re-encryption."""
    return Fernet.generate_key().decode()


def encrypt_secret(value: str) -> str:
    key = get_settings().fernet_key
    if not key:
        raise RuntimeError("FERNET_KEY is not configured")
    return Fernet(key.encode()).encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    key = get_settings().fernet_key
    if not key:
        raise RuntimeError("FERNET_KEY is not configured")
    return Fernet(key.encode()).decrypt(value.encode()).decode()
