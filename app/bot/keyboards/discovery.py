"""Keyboard builders for discovery, matching, settings, reports, and profiles."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.core.constants import REPORT_CATEGORY_LABELS


def candidate_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💗 Love", callback_data=f"disc:like:{user_id}"),
                InlineKeyboardButton(text="👎 Pass", callback_data=f"disc:pass:{user_id}"),
            ],
            [
                InlineKeyboardButton(
                    text="💌 Love + Note", callback_data=f"disc:lovenote:{user_id}"
                )
            ],
            [
                InlineKeyboardButton(text="🚫 Blokir", callback_data=f"disc:block:{user_id}"),
                InlineKeyboardButton(
                    text="⚠️ Laporkan", callback_data=f"disc:report:{user_id}"
                ),
            ],
            [
                InlineKeyboardButton(text="Filter Pencarian", callback_data="menu:filters"),
                InlineKeyboardButton(text="Menu Utama", callback_data="menu:home"),
            ],
        ]
    )


def incoming_like_prompt_keyboard(like_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💗 Mau lihat", callback_data=f"likes:view:{like_id}:0"
                ),
                InlineKeyboardButton(
                    text="🙈 Ngga dulu", callback_data=f"likes:nope:{like_id}"
                ),
            ]
        ]
    )


def incoming_likes_list_keyboard(
    like_ids: list[int],
    *,
    page: int,
    has_prev: bool,
    has_next: bool,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for index, like_id in enumerate(like_ids, start=1):
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"💗 Mau lihat ({index})",
                    callback_data=f"likes:view:{like_id}:{page}",
                )
            ]
        )
    pagination: list[InlineKeyboardButton] = []
    if has_prev:
        pagination.append(
            InlineKeyboardButton(
                text="⬅️ Kembali", callback_data=f"likes:page:{page - 1}"
            )
        )
    if has_next:
        pagination.append(
            InlineKeyboardButton(
                text="Lanjut ➡️", callback_data=f"likes:page:{page + 1}"
            )
        )
    if pagination:
        rows.append(pagination)
    rows.append([InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def likes_menu_actions_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Likes You", callback_data="menu:likes")],
            [InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")],
        ]
    )


def incoming_like_profile_keyboard(like_id: int, *, page: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💗 Love", callback_data=f"likes:love:{like_id}"
                ),
                InlineKeyboardButton(
                    text="👎 Pass", callback_data=f"likes:pass:{like_id}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Kembali", callback_data=f"likes:page:{page}"
                )
            ],
        ]
    )


def love_note_input_keyboard(target_user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Batal", callback_data=f"ln:cancel:{target_user_id}"
                )
            ]
        ]
    )


def love_note_preview_keyboard(target_user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💌 Kirim Love + Note", callback_data=f"ln:send:{target_user_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="✏️ Ubah Pesan", callback_data=f"ln:edit:{target_user_id}"
                ),
                InlineKeyboardButton(
                    text="Batal", callback_data=f"ln:cancel:{target_user_id}"
                ),
            ],
        ]
    )


def profile_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Edit Profil", callback_data="profile:edit")],
            [InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")],
        ]
    )


def settings_keyboard(*, discovery_enabled: bool) -> InlineKeyboardMarkup:
    toggle_label = "Sembunyikan dari Discovery" if discovery_enabled else "Tampilkan di Discovery"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=toggle_label, callback_data="settings:toggle_discovery")],
            [InlineKeyboardButton(text="Hapus Akun", callback_data="settings:delete_ask")],
            [InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")],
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
    for index, (match_id, name) in enumerate(matches, start=1):
        label = name if len(name) <= 38 else name[:37] + "…"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{index}. {label}", callback_data=f"match:view:{match_id}"
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(text="Cari Profil", callback_data="menu:discover"),
            InlineKeyboardButton(text="Menu Utama", callback_data="menu:home"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def filters_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="1. Fakultas", callback_data="menu:filters:cat:faculty"
                ),
                InlineKeyboardButton(
                    text="2. Angkatan", callback_data="menu:filters:cat:year"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="3. Gender", callback_data="menu:filters:cat:gender"
                ),
                InlineKeyboardButton(
                    text="4. Preferensi", callback_data="menu:filters:cat:preference"
                ),
            ],
            [InlineKeyboardButton(text="Reset Filter", callback_data="filters:reset")],
            [
                InlineKeyboardButton(text="Mulai Cari", callback_data="menu:discover"),
                InlineKeyboardButton(text="Menu Utama", callback_data="menu:home"),
            ],
        ]
    )


def match_detail_keyboard(
    match_id: int,
    *,
    status: str,
    chat_url: str | None = None,
    other_username: str | None = None,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if status == "active":
        if chat_url:
            label = (
                f"💬 Buka Chat @{other_username}"
                if other_username
                else "💬 Buka Chat Telegram"
            )
            rows.append([InlineKeyboardButton(text=label, url=chat_url)])
        rows.append(
            [
                InlineKeyboardButton(
                    text="💔 Unmatch", callback_data=f"match:unmatch_ask:{match_id}"
                ),
                InlineKeyboardButton(
                    text="🚫 Blokir", callback_data=f"match:block_ask:{match_id}"
                ),
            ]
        )
    rows.append([InlineKeyboardButton(text="Match Saya", callback_data="menu:matches")])
    rows.append([InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def unmatch_confirm_keyboard(match_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Ya, Unmatch", callback_data=f"match:unmatch:{match_id}"
                ),
                InlineKeyboardButton(text="Batal", callback_data=f"match:view:{match_id}"),
            ]
        ]
    )


def match_block_confirm_keyboard(match_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Ya, Blokir Pengguna", callback_data=f"match:block:{match_id}"
                ),
                InlineKeyboardButton(text="Batal", callback_data=f"match:view:{match_id}"),
            ]
        ]
    )


def match_notification_keyboard(
    match_id: int,
    *,
    chat_url: str | None = None,
    other_username: str | None = None,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if chat_url:
        label = (
            f"💬 Buka Chat @{other_username}"
            if other_username
            else "💬 Buka Chat Telegram"
        )
        rows.append([InlineKeyboardButton(text=label, url=chat_url)])
    rows.append(
        [
            InlineKeyboardButton(text="1. Lihat Match", callback_data=f"match:view:{match_id}"),
            InlineKeyboardButton(text="2. Cari Profil", callback_data="menu:discover"),
        ]
    )
    rows.append([InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def report_categories_keyboard(target_user_id: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for index, (key, label) in enumerate(REPORT_CATEGORY_LABELS.items(), start=1):
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{index}. {label}",
                    callback_data=f"rep:cat:{target_user_id}:{key}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="Batal", callback_data="rep:cancel")])
    rows.append([InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")])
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
