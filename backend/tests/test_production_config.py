import pytest
from cryptography.fernet import Fernet

from app import main


def configure_valid_production(monkeypatch):
    settings = main.settings
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "secret_key", "a" * 64)
    monkeypatch.setattr(settings, "master_username", "gangnet-admin")
    monkeypatch.setattr(settings, "master_password_hash", "argon2-hash")
    monkeypatch.setattr(settings, "master_bot_token", "test-master-bot-token")
    monkeypatch.setattr(settings, "master_telegram_admin_ids", "123456789")
    monkeypatch.setattr(settings, "pasarguard_base_url", "https://panel.example.test")
    monkeypatch.setattr(settings, "pasarguard_api_key", "test-api-key")
    monkeypatch.setattr(settings, "fernet_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "database_url", "postgresql+asyncpg://user:pass@db:5432/app")


def test_production_settings_accept_https_and_configured_api_key(monkeypatch):
    configure_valid_production(monkeypatch)
    main.validate_production_settings()


def test_production_rejects_missing_pasarguard_api_key(monkeypatch):
    configure_valid_production(monkeypatch)
    monkeypatch.setattr(main.settings, "pasarguard_api_key", None)
    with pytest.raises(RuntimeError, match="PASARGUARD_API_KEY is required"):
        main.validate_production_settings()


def test_production_rejects_plain_http_pasarguard_url(monkeypatch):
    configure_valid_production(monkeypatch)
    monkeypatch.setattr(main.settings, "pasarguard_base_url", "http://panel.example.test")
    with pytest.raises(RuntimeError, match="must use HTTPS"):
        main.validate_production_settings()


def test_production_rejects_missing_master_bot_admin_allowlist(monkeypatch):
    configure_valid_production(monkeypatch)
    monkeypatch.setattr(main.settings, "master_telegram_admin_ids", "")
    with pytest.raises(RuntimeError, match="MASTER_TELEGRAM_ADMIN_IDS"):
        main.validate_production_settings()
