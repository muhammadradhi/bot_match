"""Application configuration loaded from environment variables."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import EmailStr, SecretStr, field_validator, model_validator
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
    database_url: str
    secret_key: SecretStr

    allowed_email_domains: Annotated[list[str], NoDecode]
    email_backend: Literal["smtp", "console"] = "smtp"

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from_email: EmailStr | None = None
    smtp_starttls: bool = True
    smtp_timeout_seconds: int = 15

    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_resend_cooldown_seconds: int = 60
    otp_max_requests_per_hour: int = 10

    admin_telegram_ids: Annotated[list[int], NoDecode] = []
    discovery_page_size: int = 1
    like_max_per_minute: int = 30
    report_max_per_hour: int = 10

    academic_years: Annotated[list[int], NoDecode] = []
    academic_year_min: int = 2018
    academic_year_max: int = 0
    faculties: Annotated[list[str], NoDecode] = DEFAULT_FACULTIES

    @field_validator("allowed_email_domains", mode="before")
    @classmethod
    def _parse_domains(cls, value: object) -> object:
        if isinstance(value, str):
            items = value.split(",")
        elif isinstance(value, list):
            items = value
        else:
            return value
        cleaned = [str(item).strip().lower().lstrip("@") for item in items if str(item).strip()]
        return cleaned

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

    @field_validator("secret_key")
    @classmethod
    def _validate_secret_key(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 16:
            raise ValueError("SECRET_KEY must be at least 16 characters long")
        return value

    @field_validator("smtp_port")
    @classmethod
    def _validate_smtp_port(cls, value: int) -> int:
        if not 1 <= value <= 65535:
            raise ValueError("SMTP_PORT must be between 1 and 65535")
        return value

    @model_validator(mode="after")
    def _validate_combined(self) -> Settings:
        if not self.allowed_email_domains:
            raise ValueError("ALLOWED_EMAIL_DOMAINS must contain at least one domain")
        if not self.faculties:
            raise ValueError("FACULTIES must contain at least one option")
        if self.email_backend == "smtp":
            if not self.smtp_host:
                raise ValueError("SMTP_HOST is required when EMAIL_BACKEND=smtp")
            if not self.smtp_from_email:
                raise ValueError("SMTP_FROM_EMAIL is required when EMAIL_BACKEND=smtp")
        if self.app_env == "production" and self.email_backend == "console":
            raise ValueError("EMAIL_BACKEND=console is not allowed in production")
        if self.app_env == "production" and self.smtp_username and not self.smtp_password:
            raise ValueError("SMTP_PASSWORD is required when SMTP_USERNAME is set")
        if self.academic_year_max and self.academic_year_max < self.academic_year_min:
            raise ValueError("ACADEMIC_YEAR_MAX must be >= ACADEMIC_YEAR_MIN")
        return self

    @property
    def resolved_academic_year_max(self) -> int:
        return self.academic_year_max or datetime.now(UTC).year

    def valid_academic_years(self) -> list[int]:
        if self.academic_years:
            return sorted(set(self.academic_years))
        return list(range(self.academic_year_min, self.resolved_academic_year_max + 1))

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


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


def load_database_url() -> str:
    return DatabaseSettings().database_url  # type: ignore[call-arg]
