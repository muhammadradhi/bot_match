"""Keyboard builders for discovery, matching, settings, reports, and admin."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.core.constants import REPORT_CATEGORY_LABELS


def candidate_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Like", callback_data=f"disc:like:{user_id}"),
                InlineKeyboardButton(text="Lewati", callback_data=f"disc:pass:{user_id}"),
            ],
            [
                InlineKeyboardButton(text="Blokir", callback_data=f"disc:block:{user_id}"),
                InlineKeyboardButton(text="Laporkan", callback_data=f"disc:report:{user_id}"),
            ],
        ]
    )


def profile_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Edit Profil", callback_data="profile:edit")],
            [InlineKeyboardButton(text="Kembali ke Menu", callback_data="menu:home")],
        ]
    )


def settings_keyboard(*, discovery_enabled: bool) -> InlineKeyboardMarkup:
    toggle_label = "Sembunyikan dari Discovery" if discovery_enabled else "Tampilkan di Discovery"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=toggle_label, callback_data="settings:toggle_discovery")],
            [InlineKeyboardButton(text="Hapus Akun", callback_data="settings:delete_ask")],
            [InlineKeyboardButton(text="Kembali ke Menu", callback_data="menu:home")],
        ]
    )


def delete_account_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Ya, Hapus Akun", callback_data="settings:delete_confirm"
                ),
                InlineKeyboardButton(text="Batal", callback_data="menu:settings"),
            ]
        ]
    )


def matches_keyboard(matches: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for match_id, name in matches:
        label = name if len(name) <= 40 else name[:39] + "…"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"match:view:{match_id}")])
    rows.append([InlineKeyboardButton(text="Kembali ke Menu", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def match_detail_keyboard(match_id: int, *, status: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if status == "active":
        rows.append(
            [InlineKeyboardButton(text="Unmatch", callback_data=f"match:unmatch_ask:{match_id}")]
        )
    rows.append([InlineKeyboardButton(text="Match Saya", callback_data="menu:matches")])
    rows.append([InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def unmatch_confirm_keyboard(match_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Ya, Unmatch", callback_data=f"match:unmatch:{match_id}"),
                InlineKeyboardButton(text="Batal", callback_data=f"match:view:{match_id}"),
            ]
        ]
    )


def match_notification_keyboard(match_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Lihat Match", callback_data=f"match:view:{match_id}"),
                InlineKeyboardButton(text="Cari Profil", callback_data="menu:discover"),
            ]
        ]
    )


def report_categories_keyboard(target_user_id: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for key, label in REPORT_CATEGORY_LABELS.items():
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=f"rep:cat:{target_user_id}:{key}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="Batal", callback_data="rep:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def report_description_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Lewati", callback_data="rep:skip"),
                InlineKeyboardButton(text="Batal", callback_data="rep:cancel"),
            ]
        ]
    )


def admin_home_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Lihat Laporan", callback_data="admin:reports")],
            [InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")],
        ]
    )


def admin_report_keyboard(report_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Suspend", callback_data=f"adm:rv:{report_id}:suspend"),
                InlineKeyboardButton(text="Ban", callback_data=f"adm:rv:{report_id}:ban"),
                InlineKeyboardButton(text="Tolak", callback_data=f"adm:rv:{report_id}:dismiss"),
            ]
        ]
    )
