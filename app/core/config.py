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
    smtp_from_name: str = "TelMatch"
    smtp_starttls: bool = True
    smtp_use_tls: bool = False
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

    @field_validator(
        "smtp_host",
        "smtp_username",
        "smtp_password",
        "smtp_from_email",
        mode="before",
    )
    @classmethod
    def _empty_smtp_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("smtp_from_name", mode="before")
    @classmethod
    def _normalize_smtp_from_name(cls, value: object) -> object:
        if value is None:
            return "TelMatch"
        if not isinstance(value, str):
            return value
        name = value.strip()
        if "\r" in name or "\n" in name:
            raise ValueError("SMTP_FROM_NAME must not contain line breaks")
        return name or "TelMatch"

    @field_validator("smtp_timeout_seconds")
    @classmethod
    def _validate_smtp_timeout(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("SMTP_TIMEOUT_SECONDS must be positive")
        return value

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
            if self.smtp_starttls and self.smtp_use_tls:
                raise ValueError("SMTP_STARTTLS and SMTP_USE_TLS cannot both be enabled")
            if self.app_env == "production" and not (self.smtp_starttls or self.smtp_use_tls):
                raise ValueError("SMTP_STARTTLS or SMTP_USE_TLS must be enabled in production")
            has_username = bool(self.smtp_username)
            has_password = self.smtp_password is not None and bool(
                self.smtp_password.get_secret_value()
            )
            if has_username != has_password:
                raise ValueError("SMTP_USERNAME and SMTP_PASSWORD must be set together")
        if self.app_env == "production" and self.email_backend == "console":
            raise ValueError("EMAIL_BACKEND=console is not allowed in production")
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
