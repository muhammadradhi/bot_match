"""Validation schemas for authentication input."""

from __future__ import annotations

import re

from pydantic import BaseModel, EmailStr, field_validator

from app.core.constants import OTP_LENGTH

_OTP_PATTERN = re.compile(rf"^\d{{{OTP_LENGTH}}}$")


class EmailSubmission(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class OtpSubmission(BaseModel):
    otp: str

    @field_validator("otp", mode="before")
    @classmethod
    def _normalize(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("otp")
    @classmethod
    def _digits(cls, value: str) -> str:
        if not _OTP_PATTERN.match(value):
            raise ValueError("Kode OTP harus 6 digit angka")
        return value
