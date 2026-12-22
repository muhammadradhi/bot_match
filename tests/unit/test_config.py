from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import DatabaseSettings, Settings


def _base_kwargs() -> dict[str, object]:
    return {
        "_env_file": None,
        "app_env": "development",
        "bot_token": "123:TEST",
        "database_url": "postgresql+asyncpg://localhost/test",
    }


def test_admin_ids_and_faculties_are_parsed() -> None:
    settings = Settings(
        **_base_kwargs(),
        admin_telegram_ids="12, 34, 12",
        faculties="Fakultas A, Fakultas B",
    )
    assert settings.admin_telegram_ids == [12, 34, 12]
    assert settings.is_admin(12)
    assert not settings.is_admin(99)
    assert settings.faculties == ["Fakultas A", "Fakultas B"]


def test_default_faculties_use_updated_name() -> None:
    settings = Settings(**_base_kwargs())
    assert "Fakultas Komunikasi dan Ilmu Sosial" in settings.faculties
    assert "Fakultas Komunikasi dan Bisnis" not in settings.faculties


def test_empty_faculties_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), faculties="")


def test_academic_years_resolution() -> None:
    settings = Settings(**_base_kwargs(), academic_years="2023, 2022, 2023")
    assert settings.valid_academic_years() == [2022, 2023]

    ranged = Settings(**_base_kwargs(), academic_year_min=2020, academic_year_max=2022)
    assert ranged.valid_academic_years() == [2020, 2021, 2022]

    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), academic_year_min=2024, academic_year_max=2022)


def test_campus_outfit_settings_validation() -> None:
    settings = Settings(
        **_base_kwargs(),
        campus_outfit_pending_ttl_hours=24,
        campus_outfit_private_dir="  var/private/campus_outfit  ",
        campus_outfit_max_photo_bytes=12345,
    )
    assert settings.campus_outfit_pending_ttl_hours == 24
    assert settings.campus_outfit_private_dir == "var/private/campus_outfit"
    assert settings.campus_outfit_max_photo_bytes == 12345

    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), campus_outfit_pending_ttl_hours=0)
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), campus_outfit_max_photo_bytes=0)
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), campus_outfit_private_dir="   ")


def test_optional_admin_notifier_token_is_parsed() -> None:
    missing = Settings(**_base_kwargs())
    assert missing.admin_bot_token is None
    present = Settings(**_base_kwargs(), admin_bot_token="123456:ADMIN-BOT")
    assert present.admin_bot_token is not None
    assert present.admin_bot_token.get_secret_value() == "123456:ADMIN-BOT"


def test_admin_password_hash_and_auth_limits_validation() -> None:
    from argon2 import PasswordHasher

    password_hash = PasswordHasher(
        time_cost=1, memory_cost=8, parallelism=1
    ).hash("test-password-123")
    settings = Settings(
        **_base_kwargs(),
        admin_bot_password_hash=password_hash,
        admin_bot_session_ttl_minutes=10,
        admin_bot_max_login_attempts=3,
        admin_bot_lockout_minutes=5,
    )
    assert settings.admin_bot_password_hash is not None
    assert settings.admin_bot_password_hash.get_secret_value() == password_hash
    assert settings.admin_bot_session_ttl_minutes == 10
    assert settings.admin_bot_max_login_attempts == 3
    assert settings.admin_bot_lockout_minutes == 5

    empty = Settings(**_base_kwargs(), admin_bot_password_hash="  ")
    assert empty.admin_bot_password_hash is None

    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), admin_bot_password_hash="plaintext-password")
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), admin_bot_password_hash="$argon2id$broken")
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), admin_bot_session_ttl_minutes=0)
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), admin_bot_max_login_attempts=0)
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), admin_bot_lockout_minutes=0)


def test_email_settings_removed() -> None:
    settings = Settings(**_base_kwargs())
    assert not hasattr(settings, "smtp_host")
    assert not hasattr(settings, "allowed_email_domains")
    assert not hasattr(settings, "email_backend")


def test_database_settings_requires_url() -> None:
    with pytest.raises(ValidationError):
        DatabaseSettings(_env_file=None, database_url="")
    settings = DatabaseSettings(_env_file=None, database_url="postgresql+asyncpg://db/test")
    assert settings.database_url == "postgresql+asyncpg://db/test"
