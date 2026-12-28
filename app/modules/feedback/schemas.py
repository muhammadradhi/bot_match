"""Schemas for user feedback and contact-admin workflows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, field_validator

from app.core.constants import FEEDBACK_MESSAGE_MAX_LENGTH, FeedbackCategory


class FeedbackInput(BaseModel):
    category: FeedbackCategory
    message: str

    @field_validator("message", mode="before")
    @classmethod
    def _clean_message(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("Deskripsi laporan harus berupa teks.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Deskripsi laporan tidak boleh kosong.")
        if len(cleaned) > FEEDBACK_MESSAGE_MAX_LENGTH:
            raise ValueError(
                f"Deskripsi laporan terlalu panjang ({len(cleaned)} karakter). "
                f"Maksimal {FEEDBACK_MESSAGE_MAX_LENGTH} karakter."
            )
        return cleaned


@dataclass(frozen=True)
class FeedbackView:
    feedback_id: int
    user_id: int
    user_telegram_id: int
    user_telegram_username: str | None
    user_display_name: str | None
    category: str
    message: str
    status: str
    notification_delivered: bool
    notification_error: str | None
    reviewed_by_admin_telegram_id: int | None
    reviewed_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime
