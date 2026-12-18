from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _base_kwargs() -> dict[str, object]:
    return {
        "_env_file": None,
        "app_env": "development",
        "bot_token": "123:TEST",
        "database_url": "postgresql+asyncpg://localhost/test",
        "secret_key": "test-secret-key-0123456789abcdef",
        "allowed_email_domains": ["Student.Example.EDU"],
        "email_backend": "console",
    }


def test_domains_and_admin_ids_are_normalized() -> None:
    settings = Settings(**_base_kwargs(), admin_telegram_ids="12, 34")
    assert settings.allowed_email_domains == ["student.example.edu"]
    assert settings.admin_telegram_ids == [12, 34]
    assert settings.is_admin(12)
    assert not settings.is_admin(99)


def test_empty_domain_list_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(**{**_base_kwargs(), "allowed_email_domains": ""})


def test_smtp_backend_requires_host_and_sender() -> None:
    with pytest.raises(ValidationError):
        Settings(**{**_base_kwargs(), "email_backend": "smtp"})


def test_console_backend_forbidden_in_production() -> None:
    with pytest.raises(ValidationError):
        Settings(**{**_base_kwargs(), "app_env": "production", "email_backend": "console"})


def test_short_secret_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(**{**_base_kwargs(), "secret_key": "short"})


def test_academic_years_resolution() -> None:
    settings = Settings(
        **_base_kwargs(),
        academic_years="2023, 2022, 2023",
    )
    assert settings.valid_academic_years() == [2022, 2023]

    ranged = Settings(**_base_kwargs(), academic_year_min=2020, academic_year_max=2022)
    assert ranged.valid_academic_years() == [2020, 2021, 2022]


def test_faculties_must_not_be_empty() -> None:
    with pytest.raises(ValidationError):
        Settings(**_base_kwargs(), faculties="")
