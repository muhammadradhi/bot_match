"""Keyboard builders for discovery, matching, settings, reports, and profiles."""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from app.core.constants import (
    DISCOVERY_BACK_LABEL,
    DISCOVERY_BLOCK_LABEL,
    DISCOVERY_FILTER_EMPTY_LABEL,
    DISCOVERY_FILTER_LABEL,
    DISCOVERY_HOME_LABEL,
    DISCOVERY_LOVE_LABEL,
    DISCOVERY_NOTE_LABEL,
    DISCOVERY_OPTIONS_LABEL,
    DISCOVERY_PASS_LABEL,
    DISCOVERY_REPORT_LABEL,
    LOVE_NOTE_EDIT_LABEL,
    LOVE_NOTE_SEND_LABEL,
    MAIN_MENU_LABEL,
    REPORT_CATEGORY_LABELS,
    WIZARD_CANCEL_LABEL,
)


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
                InlineKeyboardButton(text="Menu Utama", callback_data="menu:home"),
                InlineKeyboardButton(text="⚠️ Laporkan", callback_data=f"disc:report:{user_id}"),
            ],
        ]
    )


def discovery_actions_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=DISCOVERY_LOVE_LABEL),
                KeyboardButton(text=DISCOVERY_PASS_LABEL),
                KeyboardButton(text=DISCOVERY_NOTE_LABEL),
                KeyboardButton(text=DISCOVERY_OPTIONS_LABEL),
                KeyboardButton(text=DISCOVERY_HOME_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih aksi profil",
    )


def discovery_options_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=DISCOVERY_BLOCK_LABEL),
                KeyboardButton(text=DISCOVERY_REPORT_LABEL),
            ],
            [
                KeyboardButton(text=DISCOVERY_FILTER_LABEL),
                KeyboardButton(text=DISCOVERY_BACK_LABEL),
            ],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih opsi profil",
    )


def discovery_empty_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=DISCOVERY_FILTER_EMPTY_LABEL),
                KeyboardButton(text=MAIN_MENU_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Ubah filter atau kembali ke menu",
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
    rows.append(
        [
            InlineKeyboardButton(text="Cari Profil", callback_data="menu:discover"),
            InlineKeyboardButton(text="Menu Utama", callback_data="menu:home"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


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
                    text="Kembali ke Daftar", callback_data=f"likes:page:{page}"
                ),
                InlineKeyboardButton(text="Menu Utama", callback_data="menu:home"),
            ],
        ]
    )


def love_note_input_keyboard(target_user_id: int | None = None) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=WIZARD_CANCEL_LABEL)]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Tulis pesan Love + Note",
    )


def love_note_preview_keyboard(target_user_id: int | None = None) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=LOVE_NOTE_SEND_LABEL),
                KeyboardButton(text=LOVE_NOTE_EDIT_LABEL),
                KeyboardButton(text=WIZARD_CANCEL_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih aksi Love + Note",
    )


def settings_keyboard(*, discovery_enabled: bool) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="1"),
                KeyboardButton(text="2"),
                KeyboardButton(text="3"),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih menu pengaturan",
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


def matches_keyboard(matches: list[tuple[int, str]]) -> ReplyKeyboardMarkup:
    numbers = [str(index) for index in range(1, len(matches) + 1)]
    rows = [
        [KeyboardButton(text=number) for number in numbers[index : index + 2]]
        for index in range(0, len(numbers), 2)
    ]
    rows.append(
        [
            KeyboardButton(text="Cari Profil"),
            KeyboardButton(text="Menu Utama"),
        ]
    )
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor match",
    )


def filters_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="1"), KeyboardButton(text="2")],
            [KeyboardButton(text="3"), KeyboardButton(text="4")],
            [KeyboardButton(text="Reset Filter"), KeyboardButton(text="Mulai Cari")],
            [KeyboardButton(text="Menu Utama")],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor filter",
    )


def match_detail_keyboard(
    match_id: int,
    *,
    status: str,
    chat_url: str | None = None,
    other_username: str | None = None,
) -> InlineKeyboardMarkup | None:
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
    if not rows:
        return None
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
            InlineKeyboardButton(text="Lihat Match", callback_data=f"match:view:{match_id}"),
            InlineKeyboardButton(text="Cari Profil", callback_data="menu:discover"),
        ]
    )
    rows.append([InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def report_categories_keyboard(target_user_id: int) -> ReplyKeyboardMarkup:
    numbers = [
        str(index)
        for index in range(1, len(REPORT_CATEGORY_LABELS) + 1)
    ]
    rows = [
        [KeyboardButton(text=number) for number in numbers[index : index + 2]]
        for index in range(0, len(numbers), 2)
    ]
    rows.append(
        [
            KeyboardButton(text="Batal"),
            KeyboardButton(text="Menu Utama"),
        ]
    )
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor alasan laporan",
    )


def report_description_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Lewati", callback_data="rep:skip"),
                InlineKeyboardButton(text="Batal", callback_data="rep:cancel"),
            ]
        ]
    )
