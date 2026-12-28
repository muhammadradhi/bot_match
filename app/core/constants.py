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
FEEDBACK_MESSAGE_MAX_LENGTH = 2000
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
LOGIN_CANCEL_LABEL = "Batal Login"
MAIN_MENU_LABEL = "Menu Utama"
NAV_DISCOVER_LABEL = "Cari Profil"
NAV_FILTERS_LABEL = "Filter Pencarian"
NAV_PROFILE_LABEL = "Profil Saya"
NAV_MATCHES_LABEL = "Match Saya"
NAV_LIKES_LABEL = "Likes You"
NAV_BLOCKS_LABEL = "Daftar Blokir"
NAV_SETTINGS_LABEL = "Pengaturan"
NAV_FEEDBACK_LABEL = "Hubungi Admin"
FEEDBACK_BACK_TO_MENU_LABEL = "5. Kembali ke Menu Utama"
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
ADMIN_MENU_FEEDBACK_LABEL = "User Feedback"
ADMIN_MENU_ACTIVITY_LABEL = "Aktivitas"
ADMIN_MENU_LOGOUT_LABEL = "Logout"
ADMIN_FEEDBACK_MARK_REVIEWED_LABEL = "Tandai Reviewed"
ADMIN_FEEDBACK_MARK_RESOLVED_LABEL = "Tandai Resolved"
LIKE_PROFILE_LOVE_LABEL = "💗 Love"
LIKE_PROFILE_PASS_LABEL = "👎 Pass"
LIKE_PROFILE_BACK_LABEL = "↩️ Kembali ke Daftar"
LIKE_PROFILE_HOME_LABEL = "🏠 Menu Utama"
USERNAME_CHECK_LABEL = "Cek Username Lagi"
VERIFICATION_START_LABEL = "Ajukan Verifikasi"
VERIFICATION_RESUBMIT_LABEL = "Ajukan Ulang"
VERIFICATION_CHECK_STATUS_LABEL = "Cek Status"
LIKE_NOTIFY_VIEW_LABEL = "💗 Mau lihat"
LIKE_NOTIFY_NOPE_LABEL = "🙈 Ngga dulu"
MATCH_CHAT_LABEL = "💬 Buka Chat"
MATCH_UNMATCH_LABEL = "💔 Unmatch"
MATCH_BLOCK_LABEL = "🚫 Blokir"
MATCH_NOTIFY_VIEW_LABEL = "Lihat Match"
UNMATCH_CONFIRM_LABEL = "Ya, Unmatch"
UNMATCH_CANCEL_LABEL = "Batal"
BLOCK_CONFIRM_LABEL = "Ya, Blokir Pengguna"
DELETE_ACCOUNT_CONFIRM_LABEL = "Ya, Hapus Akun"
UNBLOCK_ASK_LABEL = "Buka Blokir"
UNBLOCK_CONFIRM_LABEL = "Konfirmasi Unblock"
CHAT_OPEN_ACCEPT_PREFIX = "Buka chat dengan @"
CHAT_OPEN_DECLINE_PREFIX = "Bukan chat dengan @"
CHAT_OPEN_ACCEPT_FALLBACK = "Buka chat dengan pasangan"
CHAT_OPEN_DECLINE_FALLBACK = "Bukan chat dengan pasangan ini"
ADMIN_VERIFICATION_APPROVE_LABEL = "Setujui"
ADMIN_VERIFICATION_REJECT_LABEL = "Tolak"
ADMIN_VERIFICATION_BACK_LABEL = "Kembali ke Antrean"
ADMIN_SEARCH_USER_LABEL = "Cari Pengguna"
ADMIN_SEARCH_AGAIN_LABEL = "Cari Lagi"
ADMIN_REPORT_SUSPEND_LABEL = "Suspend"
ADMIN_REPORT_BAN_LABEL = "Ban"
ADMIN_REPORT_DISMISS_LABEL = "Tolak"
ADMIN_USER_RESTORE_LABEL = "Pulihkan"
ADMIN_REFRESH_LABEL = "Segarkan"
ADMIN_PREV_LABEL = "Sebelumnya"
ADMIN_NEXT_LABEL = "Berikutnya"
ADMIN_VERIFICATION_NOTIFY_REVIEW_PREFIX = "Tinjau Pengajuan #"

# --- General Announcement (text-only broadcast from Admin Bot) ---
ADMIN_MENU_ANNOUNCEMENT_LABEL = "Pengumuman"
ADMIN_ANNOUNCEMENT_CREATE_LABEL = "Buat Pengumuman"
ADMIN_ANNOUNCEMENT_HISTORY_LABEL = "Riwayat Pengumuman"
ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL = "Kembali ke Menu Utama"
ADMIN_ANNOUNCEMENT_BACK_PENGUMUMAN_LABEL = "Kembali ke Menu Pengumuman"
ADMIN_ANNOUNCEMENT_SEND_LABEL = "Kirim Sekarang"
ADMIN_ANNOUNCEMENT_EDIT_LABEL = "Edit Pesan"
ADMIN_ANNOUNCEMENT_CANCEL_LABEL = "Batalkan"
GENERAL_ANNOUNCEMENT_MAX_LENGTH = 3000
GENERAL_ANNOUNCEMENT_STATUS_LABELS: dict[str, str] = {
    "pending": "Pending",
    "in_progress": "In Progress",
    "completed": "Completed",
    "failed": "Failed",
}

# --- Shutdown Announcement & Automatic Recovery Broadcast ---
ADMIN_MENU_SHUTDOWN_LABEL = "Pengumuman Shutdown"
SHUTDOWN_CONFIRM_LABEL = "Ya, Kirim Pengumuman"
SHUTDOWN_TYPE_MAINTENANCE = "maintenance"
SHUTDOWN_TYPE_OFFLINE_MODE = "offline_mode"
SHUTDOWN_TYPE_LABELS: dict[str, str] = {
    "maintenance": "Maintenance",
    "offline_mode": "Offline Mode",
}

ANNOUNCEMENT_STATUS_PENDING = "pending"
ANNOUNCEMENT_STATUS_IN_PROGRESS = "in_progress"
ANNOUNCEMENT_STATUS_COMPLETED = "completed"
ANNOUNCEMENT_STATUS_FAILED = "failed"

RECOVERY_STATUS_NONE = "none"
RECOVERY_STATUS_PENDING = "pending"
RECOVERY_STATUS_IN_PROGRESS = "in_progress"
RECOVERY_STATUS_COMPLETED = "completed"
RECOVERY_STATUS_FAILED = "failed"

DELIVERY_TYPE_INITIAL = "initial"
DELIVERY_TYPE_RECOVERY = "recovery"

DELIVERY_STATUS_SENT = "sent"
DELIVERY_STATUS_FAILED = "failed"
DELIVERY_STATUS_PENDING = "pending"


def shutdown_maintenance_title() -> str:
    return "Pengumuman Pemeliharaan TelMatch"


def shutdown_maintenance_content() -> str:
    return (
        "<b>🔧 TelMatch Sedang Pemeliharaan</b>\n\n"
        "Layanan TelMatch sedang dalam pemeliharaan sementara.\n"
        "Beberapa fitur mungkin tidak tersedia selama ini.\n\n"
        "Kami akan segera menginformasikan kapan layanan kembali "
        "beroperasi normal.\n\n"
        "Terima kasih telah bersabar."
    )


def shutdown_offline_title() -> str:
    return "TelMatch Tidak Tersedia"


def shutdown_offline_content() -> str:
    return (
        "<b>🛑 TelMatch Tidak Tersedia</b>\n\n"
        "Layanan TelMatch sedang tidak dapat diakses (mode offline).\n"
        "Kami akan segera memulihkan layanan.\n\n"
        "Terima kasih."
    )


def shutdown_recovery_title() -> str:
    return "TelMatch Kembali Tersedia"


def shutdown_recovery_content() -> str:
    return (
        "<b>✅ TelMatch Kembali Tersedia</b>\n\n"
        "Layanan TelMatch telah kembali beroperasi normal.\n"
        "Kamu dapat kembali menggunakan fitur penemuan teman, like, dan "
        "match.\n\n"
        "Selamat menggunakan TelMatch."
    )


def shutdown_content_by_type(announcement_type: str) -> str:
    if announcement_type == SHUTDOWN_TYPE_MAINTENANCE:
        return shutdown_maintenance_content()
    if announcement_type == SHUTDOWN_TYPE_OFFLINE_MODE:
        return shutdown_offline_content()
    return shutdown_recovery_content()


def shutdown_title_by_type(announcement_type: str) -> str:
    if announcement_type == SHUTDOWN_TYPE_MAINTENANCE:
        return shutdown_maintenance_title()
    if announcement_type == SHUTDOWN_TYPE_OFFLINE_MODE:
        return shutdown_offline_title()
    return shutdown_recovery_title()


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
        NAV_FEEDBACK_LABEL,
    }
)
GLOBAL_ACTION_LABELS: frozenset[str] = frozenset(
    {
        MATCH_NOTIFY_VIEW_LABEL,
        LIKE_NOTIFY_VIEW_LABEL,
        LIKE_NOTIFY_NOPE_LABEL,
        USERNAME_CHECK_LABEL,
        VERIFICATION_START_LABEL,
        VERIFICATION_RESUBMIT_LABEL,
        VERIFICATION_CHECK_STATUS_LABEL,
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


class FeedbackCategory(StrEnum):
    BUG = "bug"
    ISSUE = "issue"
    SUGGESTION = "suggestion"
    OTHER = "other"


class FeedbackStatus(StrEnum):
    PENDING = "pending"
    REVIEWED = "reviewed"
    RESOLVED = "resolved"


FEEDBACK_CATEGORY_LABELS: dict[str, str] = {
    "bug": "1. Laporkan Bug",
    "issue": "2. Laporkan Kendala",
    "suggestion": "3. Saran & Masukan",
    "other": "4. Pertanyaan Lainnya",
}

FEEDBACK_CATEGORY_DISPLAY_LABELS: dict[str, str] = {
    "bug": "Laporkan Bug",
    "issue": "Laporkan Kendala",
    "suggestion": "Saran & Masukan",
    "other": "Pertanyaan Lainnya",
}

FEEDBACK_CATEGORY_NOTIFICATION_LABELS: dict[str, str] = {
    "bug": "Bug Report",
    "issue": "Usage Issue",
    "suggestion": "Suggestion & Feedback",
    "other": "Other Question",
}

FEEDBACK_STATUS_LABELS: dict[str, str] = {
    "pending": "Pending",
    "reviewed": "Reviewed",
    "resolved": "Resolved",
}
