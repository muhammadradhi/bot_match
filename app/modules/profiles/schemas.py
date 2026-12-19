"""Profile validation schemas for the seven product fields."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.core.constants import (
    DESCRIPTION_MAX_LENGTH,
    NAME_MAX_LENGTH,
    NAME_MIN_LENGTH,
    Gender,
    Preference,
)

_DISALLOWED_CONTROL_CHARS = frozenset(chr(code) for code in range(32) if chr(code) not in "\n\t")


@dataclass(frozen=True)
class ProfileInfo:
    """Immutable snapshot of a profile's seven product fields."""

    photo_file_id: str
    gender: str
    name: str
    academic_year: int
    faculty: str
    description: str | None
    preference: str

    @classmethod
    def from_profile(cls, profile: Any) -> ProfileInfo:
        return cls(
            photo_file_id=profile.photo_file_id,
            gender=profile.gender,
            name=profile.name,
            academic_year=profile.academic_year,
            faculty=profile.faculty,
            description=profile.description,
            preference=profile.preference,
        )


class ProfileInput(BaseModel):
    photo_file_id: str = Field(min_length=1, max_length=255)
    gender: Gender
    name: str
    academic_year: int
    faculty: str = Field(min_length=1, max_length=120)
    description: str | None = None
    preference: Preference

    @field_validator("photo_file_id", "faculty", mode="before")
    @classmethod
    def _strip_required(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        cleaned = " ".join(value.split())
        if any(char in cleaned for char in "\n\t"):
            cleaned = " ".join(cleaned.split())
        return cleaned

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        if len(value) < NAME_MIN_LENGTH:
            raise ValueError(f"Nama minimal {NAME_MIN_LENGTH} karakter.")
        if len(value) > NAME_MAX_LENGTH:
            raise ValueError(f"Nama maksimal {NAME_MAX_LENGTH} karakter.")
        if any(char in _DISALLOWED_CONTROL_CHARS for char in value):
            raise ValueError("Nama mengandung karakter yang tidak diizinkan.")
        return value

    @field_validator("description", mode="before")
    @classmethod
    def _clean_description(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("description")
    @classmethod
    def _validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if len(value) > DESCRIPTION_MAX_LENGTH:
            raise ValueError(f"Deskripsi maksimal {DESCRIPTION_MAX_LENGTH} karakter.")
        if any(char in _DISALLOWED_CONTROL_CHARS for char in value):
            raise ValueError("Deskripsi mengandung karakter yang tidak diizinkan.")
        return value

    @field_validator("gender", mode="before")
    @classmethod
    def _normalize_gender(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("preference", mode="before")
    @classmethod
    def _normalize_preference(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value
