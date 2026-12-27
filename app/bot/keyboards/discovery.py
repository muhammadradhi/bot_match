"""Keyboard builders for discovery, matching, settings, reports, and profiles."""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from app.core.constants import (
    BACK_TO_LIST_LABEL,
    BLOCK_CONFIRM_LABEL,
    CHAT_OPEN_ACCEPT_FALLBACK,
    CHAT_OPEN_ACCEPT_PREFIX,
    CHAT_OPEN_DECLINE_FALLBACK,
    CHAT_OPEN_DECLINE_PREFIX,
    DELETE_ACCOUNT_CONFIRM_LABEL,
    DESCRIPTION_SKIP_LABEL,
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
    LIKE_NOTIFY_NOPE_LABEL,
    LIKE_NOTIFY_VIEW_LABEL,
    LOVE_NOTE_EDIT_LABEL,
    LOVE_NOTE_SEND_LABEL,
    MAIN_MENU_LABEL,
    MATCH_BLOCK_LABEL,
    MATCH_CHAT_LABEL,
    MATCH_NOTIFY_VIEW_LABEL,
    MATCH_UNMATCH_LABEL,
    NAV_DISCOVER_LABEL,
    REPORT_CATEGORY_LABELS,
    UNMATCH_CONFIRM_LABEL,
    WIZARD_CANCEL_LABEL,
)


def candidate_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    return discovery_actions_keyboard()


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


def incoming_like_prompt_keyboard(like_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=LIKE_NOTIFY_VIEW_LABEL),
                KeyboardButton(text=LIKE_NOTIFY_NOPE_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih aksi notifikasi Like",
    )


def incoming_likes_list_keyboard(
    like_ids: list[int],
    *,
    page: int,
    has_prev: bool,
    has_next: bool,
) -> ReplyKeyboardMarkup:
    numbers = [str(index) for index in range(1, len(like_ids) + 1)]
    rows = [
        [KeyboardButton(text=number) for number in numbers[index : index + 2]]
        for index in range(0, len(numbers), 2)
    ]
    pagination: list[KeyboardButton] = []
    if has_prev:
        pagination.append(KeyboardButton(text="⬅️ Kembali"))
    if has_next:
        pagination.append(KeyboardButton(text="Lanjut ➡️"))
    if pagination:
        rows.append(pagination)
    rows.append(
        [
            KeyboardButton(text=NAV_DISCOVER_LABEL),
            KeyboardButton(text=MAIN_MENU_LABEL),
        ]
    )
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor Like masuk",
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


def delete_account_confirm_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=DELETE_ACCOUNT_CONFIRM_LABEL),
                KeyboardButton(text=WIZARD_CANCEL_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Konfirmasi hapus akun",
    )


def matches_keyboard(matches: list[tuple[int, str]]) -> ReplyKeyboardMarkup:
    numbers = [str(index) for index in range(1, len(matches) + 1)]
    rows = [
        [KeyboardButton(text=number) for number in numbers[index : index + 2]]
        for index in range(0, len(numbers), 2)
    ]
    rows.append(
        [
            KeyboardButton(text=NAV_DISCOVER_LABEL),
            KeyboardButton(text=MAIN_MENU_LABEL),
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
            [KeyboardButton(text=MAIN_MENU_LABEL)],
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
) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    if status == "active":
        actions: list[KeyboardButton] = []
        if chat_url:
            actions.append(KeyboardButton(text=MATCH_CHAT_LABEL))
        actions.extend(
            [
                KeyboardButton(text=MATCH_UNMATCH_LABEL),
                KeyboardButton(text=MATCH_BLOCK_LABEL),
            ]
        )
        rows.append(actions)
    rows.append(
        [
            KeyboardButton(text=BACK_TO_LIST_LABEL),
            KeyboardButton(text=MAIN_MENU_LABEL),
        ]
    )
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih aksi match",
    )


def unmatch_confirm_keyboard(match_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=UNMATCH_CONFIRM_LABEL),
                KeyboardButton(text=WIZARD_CANCEL_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Konfirmasi Unmatch",
    )


def match_block_confirm_keyboard(match_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=BLOCK_CONFIRM_LABEL),
                KeyboardButton(text=WIZARD_CANCEL_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Konfirmasi blokir pengguna",
    )


def match_notification_keyboard(
    match_id: int,
    *,
    chat_url: str | None = None,
    other_username: str | None = None,
) -> InlineKeyboardMarkup | None:
    if not chat_url:
        return None
    if other_username:
        label = f"{CHAT_OPEN_ACCEPT_PREFIX}{other_username}"
    else:
        label = CHAT_OPEN_ACCEPT_FALLBACK
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, url=chat_url)]]
    )


def match_notification_reply_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=MATCH_NOTIFY_VIEW_LABEL),
                KeyboardButton(text=NAV_DISCOVER_LABEL),
            ],
            [KeyboardButton(text=MAIN_MENU_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih aksi match",
    )


def chat_open_keyboard(
    match_id: int,
    *,
    chat_url: str,
    other_username: str | None,
) -> InlineKeyboardMarkup:
    if other_username:
        accept_label = f"{CHAT_OPEN_ACCEPT_PREFIX}{other_username}"
        decline_label = f"{CHAT_OPEN_DECLINE_PREFIX}{other_username}"
    else:
        accept_label = CHAT_OPEN_ACCEPT_FALLBACK
        decline_label = CHAT_OPEN_DECLINE_FALLBACK
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=accept_label, url=chat_url)],
            [
                InlineKeyboardButton(
                    text=decline_label,
                    callback_data=f"match:chat_decline:{match_id}",
                )
            ],
        ]
    )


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
            KeyboardButton(text=WIZARD_CANCEL_LABEL),
            KeyboardButton(text=MAIN_MENU_LABEL),
        ]
    )
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor alasan laporan",
    )


def report_description_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=DESCRIPTION_SKIP_LABEL),
                KeyboardButton(text=WIZARD_CANCEL_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Tulis penjelasan atau pilih Lewati/Batal",
    )
