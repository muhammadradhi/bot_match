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
WIZARD_SAVE_LABEL = "Simpan Profil"
DISCOVERY_LOVE_LABEL = "💗"
DISCOVERY_PASS_LABEL = "👎"
DISCOVERY_NOTE_LABEL = "💌"
DISCOVERY_OPTIONS_LABEL = "⋯"
DISCOVERY_HOME_LABEL = "🏠"
DISCOVERY_BLOCK_LABEL = "🚫 Blokir"
DISCOVERY_REPORT_LABEL = "⚠️ Laporkan"
DISCOVERY_FILTER_LABEL = "🔍 Filter"
DISCOVERY_FILTER_EMPTY_LABEL = "Filter"
DISCOVERY_BACK_LABEL = "Kembali"
LOVE_NOTE_SEND_LABEL = "Kirim"
LOVE_NOTE_EDIT_LABEL = "Ubah"
DESCRIPTION_SKIP_LABEL = "Lewati"
DESCRIPTION_CLEAR_LABEL = "Hapus Deskripsi"
POST_DELETE_CREATE_LABEL = "Buat Akun Baru"
POST_DELETE_LATER_LABEL = "Nanti Saja"
START_LABEL = "Start"
LOGIN_ADMIN_LABEL = "Login Admin"
MAIN_MENU_LABEL = "Menu Utama"
NAV_DISCOVER_LABEL = "Cari Profil"
NAV_FILTERS_LABEL = "Filter Pencarian"
NAV_PROFILE_LABEL = "Profil Saya"
NAV_MATCHES_LABEL = "Match Saya"
NAV_LIKES_LABEL = "Likes You"
NAV_BLOCKS_LABEL = "Daftar Blokir"
NAV_SETTINGS_LABEL = "Pengaturan"
EDIT_PROFILE_LABEL = "Edit Profil"
BACK_TO_LIST_LABEL = "Kembali ke Daftar"
BACK_TO_PROFILE_LABEL = "Kembali ke Profil"
BACK_TO_PREVIEW_LABEL = "Kembali ke Preview"
EDIT_WIZARD_LABEL = "Ubah Data"
PROFILE_FIELD_LABELS: dict[str, str] = {
    "photo": "Foto",
    "gender": "Gender",
    "name": "Nama",
    "year": "Angkatan",
    "faculty": "Fakultas",
    "description": "Deskripsi",
    "preference": "Preferensi",
}
ADMIN_BACK_TO_MENU_LABEL = "Kembali ke Menu"
ADMIN_LOGOUT_LABEL = "Logout Admin"
ADMIN_MENU_VERIFICATION_LABEL = "Verifikasi"
ADMIN_MENU_REPORTS_LABEL = "Laporan"
ADMIN_MENU_USERS_LABEL = "Cari User"
ADMIN_MENU_DASHBOARD_LABEL = "Dashboard"
ADMIN_MENU_ACTIVITY_LABEL = "Aktivitas"
ADMIN_MENU_LOGOUT_LABEL = "Logout"
LIKE_PROFILE_LOVE_LABEL = "💗 Love"
LIKE_PROFILE_PASS_LABEL = "👎 Pass"
LIKE_PROFILE_BACK_LABEL = "↩️ Kembali ke Daftar"
LIKE_PROFILE_HOME_LABEL = "🏠 Menu Utama"

GLOBAL_NAVIGATION_LABELS: frozenset[str] = frozenset(
    {
        MAIN_MENU_LABEL,
        NAV_DISCOVER_LABEL,
        NAV_FILTERS_LABEL,
        NAV_PROFILE_LABEL,
        NAV_MATCHES_LABEL,
        NAV_LIKES_LABEL,
        NAV_BLOCKS_LABEL,
        NAV_SETTINGS_LABEL,
    }
)


def is_post_delete_create_text(text: str | None) -> bool:
    return (text or "").strip() == POST_DELETE_CREATE_LABEL


def is_post_delete_later_text(text: str | None) -> bool:
    return (text or "").strip() == POST_DELETE_LATER_LABEL


def is_start_text(text: str | None) -> bool:
    return (text or "").strip() == START_LABEL


def is_login_admin_text(text: str | None) -> bool:
    return (text or "").strip() == LOGIN_ADMIN_LABEL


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
