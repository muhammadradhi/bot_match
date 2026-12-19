"""Validation schemas for report input and admin review views."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, field_validator

from app.core.constants import (
    REPORT_DESCRIPTION_MAX_LENGTH,
    ReportCategory,
)
from app.modules.profiles.schemas import ProfileInfo


class ReportInput(BaseModel):
    category: ReportCategory
    description: str | None = None

    @field_validator("category", mode="before")
    @classmethod
    def _normalize_category(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("description", mode="before")
    @classmethod
    def _clean_description(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                return None
            return cleaned
        return value

    @field_validator("description")
    @classmethod
    def _validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if len(value) > REPORT_DESCRIPTION_MAX_LENGTH:
            raise ValueError(
                f"Penjelasan laporan maksimal {REPORT_DESCRIPTION_MAX_LENGTH} karakter."
            )
        return value


@dataclass(frozen=True)
class BlockedUserView:
    user_id: int
    profile: ProfileInfo
    blocked_at: datetime


@dataclass(frozen=True)
class ReportView:
    report_id: int
    category: str
    description: str | None
    status: str
    created_at: datetime
    reporter_user_id: int
    reporter_name: str | None
    reported_user_id: int
    reported_telegram_id: int
    reported_name: str | None
    reported_account_status: str
    reviewed_at: datetime | None = None
