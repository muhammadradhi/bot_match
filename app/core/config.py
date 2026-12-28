"""Application configuration loaded from environment variables."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Literal

from argon2 import extract_parameters
from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.core.constants import DEFAULT_FACULTIES


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "TelMatch"
    log_level: str = "INFO"

    bot_token: SecretStr
    admin_bot_token: SecretStr | None = None
    database_url: str

    admin_telegram_ids: Annotated[list[int], NoDecode] = []
    admin_bot_password_hash: SecretStr | None = None
    admin_bot_session_ttl_minutes: int = 15
    admin_bot_max_login_attempts: int = 5
    admin_bot_lockout_minutes: int = 15
    discovery_page_size: int = 1
    like_max_per_minute: int = 30
    report_max_per_hour: int = 10
    feedback_max_per_hour: int = 10

    academic_years: Annotated[list[int], NoDecode] = []
    academic_year_min: int = 2018
    academic_year_max: int = 0
    faculties: Annotated[list[str], NoDecode] = DEFAULT_FACULTIES

    # Campus Outfit verification. Evidence is kept only in private app storage
    # for the configured review window, then deleted. Pending submissions older
    # than the TTL are automatically rejected and their evidence is removed.
    campus_outfit_pending_ttl_hours: int = 72
    campus_outfit_private_dir: str = "var/private/campus_outfit"
    campus_outfit_max_photo_bytes: int = 5 * 1024 * 1024

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("DATABASE_URL must not be empty")
        return cleaned

    @field_validator("admin_bot_password_hash", mode="before")
    @classmethod
    def _validate_admin_password_hash(cls, value: object) -> object:
        if value is None:
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
        cleaned = raw.strip()
        if not cleaned:
            return None
        if not cleaned.startswith("$argon2id$"):
            raise ValueError("ADMIN_BOT_PASSWORD_HASH must be an Argon2id hash")
        try:
            extract_parameters(cleaned)
        except Exception as exc:  # noqa: BLE001 - never echo the hash value
            raise ValueError("ADMIN_BOT_PASSWORD_HASH is not a valid Argon2id hash") from exc
        return cleaned

    @field_validator(
        "admin_bot_session_ttl_minutes",
        "admin_bot_max_login_attempts",
        "admin_bot_lockout_minutes",
    )
    @classmethod
    def _validate_admin_auth_limits(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Admin bot session and login limits must be positive")
        return value

    @field_validator("admin_telegram_ids", mode="before")
    @classmethod
    def _parse_admin_ids(cls, value: object) -> object:
        if isinstance(value, str):
            items = value.split(",")
        elif isinstance(value, list):
            items = value
        else:
            return value
        result: list[int] = []
        for item in items:
            text = str(item).strip()
            if not text:
                continue
            result.append(int(text))
        return result

    @field_validator("faculties", mode="before")
    @classmethod
    def _parse_faculties(cls, value: object) -> object:
        if isinstance(value, str):
            items = value.split(",")
        elif isinstance(value, list):
            items = value
        else:
            return value
        return [str(item).strip() for item in items if str(item).strip()]

    @field_validator("faculties")
    @classmethod
    def _validate_faculties(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("FACULTIES must not be empty")
        return value

    @field_validator("academic_years", mode="before")
    @classmethod
    def _parse_academic_years(cls, value: object) -> object:
        if isinstance(value, str):
            items = value.split(",")
        elif isinstance(value, list):
            items = value
        else:
            return value
        return [int(str(item).strip()) for item in items if str(item).strip()]

    @field_validator("academic_years")
    @classmethod
    def _validate_academic_years(cls, value: list[int]) -> list[int]:
        if any(year <= 0 for year in value):
            raise ValueError("ACADEMIC_YEARS must contain positive years")
        return value

    @field_validator("academic_year_max")
    @classmethod
    def _validate_academic_year_max(cls, value: int, info) -> int:
        if value < 0:
            raise ValueError("ACADEMIC_YEAR_MAX must not be negative")
        minimum = info.data.get("academic_year_min")
        if value and minimum is not None and value < minimum:
            raise ValueError("ACADEMIC_YEAR_MAX must be >= ACADEMIC_YEAR_MIN")
        return value

    @field_validator("campus_outfit_pending_ttl_hours")
    @classmethod
    def _validate_campus_outfit_ttl(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("CAMPUS_OUTFIT_PENDING_TTL_HOURS must be positive")
        return value

    @field_validator("campus_outfit_max_photo_bytes")
    @classmethod
    def _validate_campus_outfit_photo_size(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("CAMPUS_OUTFIT_MAX_PHOTO_BYTES must be positive")
        return value

    @field_validator("campus_outfit_private_dir")
    @classmethod
    def _validate_campus_outfit_private_dir(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("CAMPUS_OUTFIT_PRIVATE_DIR must not be empty")
        return cleaned

    def valid_academic_years(self) -> list[int]:
        if self.academic_years:
            return sorted(set(self.academic_years))
        return list(range(self.academic_year_min, self.resolved_academic_year_max + 1))

    @property
    def resolved_academic_year_max(self) -> int:
        return self.academic_year_max or datetime.now(UTC).year

    def is_admin(self, telegram_id: int) -> bool:
        return telegram_id in self.admin_telegram_ids


class DatabaseSettings(BaseSettings):
    """Minimal settings for migration and maintenance scripts."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    database_url: str

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("DATABASE_URL must not be empty")
        return cleaned


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


def load_database_url() -> str:
    return DatabaseSettings().database_url  # type: ignore[call-arg]
