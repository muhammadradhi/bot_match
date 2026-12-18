"""Shared domain constants and display labels."""

from __future__ import annotations

from enum import StrEnum

GENDER_LABELS: dict[str, str] = {"M": "Laki-laki", "F": "Perempuan"}

PREFERENCE_LABELS: dict[str, str] = {
    "dating": "Dating",
    "just_friend": "Just Friend",
    "study_buddy": "Study Buddy",
}

ACCOUNT_STATUS_LABELS: dict[str, str] = {
    "active": "Aktif",
    "suspended": "Ditangguhkan",
    "banned": "Dibanned",
}

REPORT_CATEGORY_LABELS: dict[str, str] = {
    "spam": "Spam",
    "harassment": "Pelecehan",
    "inappropriate_content": "Konten tidak pantas",
    "fake_profile": "Profil palsu",
    "other": "Lainnya",
}

REPORT_STATUS_LABELS: dict[str, str] = {
    "open": "Terbuka",
    "dismissed": "Ditolak",
    "actioned": "Ditindak",
}

DEFAULT_FACULTIES: list[str] = [
    "Fakultas Teknik Elektro",
    "Fakultas Informatika",
    "Fakultas Rekayasa Industri",
    "Fakultas Ekonomi dan Bisnis",
    "Fakultas Komunikasi dan Bisnis",
    "Fakultas Ilmu Terapan",
    "Fakultas Industri Kreatif",
]

NAME_MIN_LENGTH = 2
NAME_MAX_LENGTH = 50
DESCRIPTION_MIN_LENGTH = 1
DESCRIPTION_MAX_LENGTH = 500
REPORT_DESCRIPTION_MAX_LENGTH = 500
MAX_PHOTO_BYTES = 5 * 1024 * 1024

OTP_LENGTH = 6


class Gender(StrEnum):
    M = "M"
    F = "F"


class Preference(StrEnum):
    DATING = "dating"
    JUST_FRIEND = "just_friend"
    STUDY_BUDDY = "study_buddy"


class AccountStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    BANNED = "banned"


class MatchStatus(StrEnum):
    ACTIVE = "active"
    UNMATCHED = "unmatched"


class ReportCategory(StrEnum):
    SPAM = "spam"
    HARASSMENT = "harassment"
    INAPPROPRIATE_CONTENT = "inappropriate_content"
    FAKE_PROFILE = "fake_profile"
    OTHER = "other"


class ReportStatus(StrEnum):
    OPEN = "open"
    DISMISSED = "dismissed"
    ACTIONED = "actioned"
