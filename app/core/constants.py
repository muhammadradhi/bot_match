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
    "Fakultas Komunikasi dan Ilmu Sosial",
    "Fakultas Ilmu Terapan",
    "Fakultas Industri Kreatif",
]

NAME_MIN_LENGTH = 2
NAME_MAX_LENGTH = 50
DESCRIPTION_MAX_LENGTH = 500
REPORT_DESCRIPTION_MAX_LENGTH = 500
LOVE_NOTE_MAX_LENGTH = 200
BLOCK_LIST_PAGE_SIZE = 5
INCOMING_LIKES_PAGE_SIZE = 5
MAX_PHOTO_BYTES = 5 * 1024 * 1024
CAMPUS_OUTFIT_REJECTION_REASON_MAX_LENGTH = 500

GENDER_FILTER_LABELS: dict[str, str] = {"M": "Laki-laki", "F": "Perempuan"}
ALL_FACULTIES_LABEL = "Semua Fakultas"
ALL_YEARS_LABEL = "Semua Angkatan"
ALL_GENDERS_LABEL = "Semua Gender"
ALL_PREFERENCES_LABEL = "Semua Preferensi"
FILTER_DONE_LABEL = "Selesai"
FILTER_BACK_LABEL = "Kembali"
WIZARD_BACK_LABEL = "Kembali"
WIZARD_CANCEL_LABEL = "Batal"
DESCRIPTION_SKIP_LABEL = "Lewati"
DESCRIPTION_CLEAR_LABEL = "Hapus Deskripsi"
POST_DELETE_CREATE_LABEL = "Buat Akun Baru"
POST_DELETE_LATER_LABEL = "Nanti Saja"


def is_post_delete_create_text(text: str | None) -> bool:
    return (text or "").strip() == POST_DELETE_CREATE_LABEL


def is_post_delete_later_text(text: str | None) -> bool:
    return (text or "").strip() == POST_DELETE_LATER_LABEL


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


class VerificationStatus(StrEnum):
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


VERIFICATION_STATUS_LABELS: dict[str, str] = {
    "PENDING_REVIEW": "Sedang diperiksa",
    "APPROVED": "Disetujui",
    "REJECTED": "Ditolak",
}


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
