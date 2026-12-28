"""Common keyboard builders."""

from __future__ import annotations

from collections.abc import Sequence

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from app.core.constants import (
    BACK_TO_LIST_LABEL,
    FEEDBACK_BACK_TO_MENU_LABEL,
    FEEDBACK_CATEGORY_LABELS,
    LIKE_PROFILE_BACK_LABEL,
    LIKE_PROFILE_HOME_LABEL,
    LIKE_PROFILE_LOVE_LABEL,
    LIKE_PROFILE_PASS_LABEL,
    MAIN_MENU_LABEL,
    NAV_BLOCKS_LABEL,
    NAV_DISCOVER_LABEL,
    NAV_FILTERS_LABEL,
    NAV_LIKES_LABEL,
    NAV_MATCHES_LABEL,
    NAV_PROFILE_LABEL,
    NAV_SETTINGS_LABEL,
    START_LABEL,
    USERNAME_CHECK_LABEL,
    WIZARD_CANCEL_LABEL,
)


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="1"),
                KeyboardButton(text="2"),
                KeyboardButton(text="3"),
                KeyboardButton(text="4"),
            ],
            [
                KeyboardButton(text="5"),
                KeyboardButton(text="6"),
                KeyboardButton(text="7"),
                KeyboardButton(text="8"),
            ],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih menu 1-8",
    )


def feedback_category_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=FEEDBACK_CATEGORY_LABELS["bug"]),
                KeyboardButton(text=FEEDBACK_CATEGORY_LABELS["issue"]),
            ],
            [
                KeyboardButton(text=FEEDBACK_CATEGORY_LABELS["suggestion"]),
                KeyboardButton(text=FEEDBACK_CATEGORY_LABELS["other"]),
            ],
            [KeyboardButton(text=FEEDBACK_BACK_TO_MENU_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih kategori laporan",
    )


def feedback_message_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=WIZARD_CANCEL_LABEL)]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Tulis laporan atau masukan kamu",
    )


def start_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=START_LABEL)]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Tekan Start untuk memulai",
    )


def navigation_reply_keyboard(
    *,
    back_label: str | None = None,
    extra_labels: Sequence[str] = (),
) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    if back_label is not None:
        rows.append([KeyboardButton(text=back_label)])
    if extra_labels:
        rows.append([KeyboardButton(text=label) for label in extra_labels])
    rows.extend(
        [
            [
                KeyboardButton(text=NAV_DISCOVER_LABEL),
                KeyboardButton(text=NAV_FILTERS_LABEL),
            ],
            [
                KeyboardButton(text=NAV_PROFILE_LABEL),
                KeyboardButton(text=NAV_MATCHES_LABEL),
            ],
            [
                KeyboardButton(text=NAV_LIKES_LABEL),
                KeyboardButton(text=NAV_BLOCKS_LABEL),
            ],
            [
                KeyboardButton(text=NAV_SETTINGS_LABEL),
                KeyboardButton(text=MAIN_MENU_LABEL),
            ],
        ]
    )
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Gunakan tombol navigasi",
    )


def discovery_nav_keyboard() -> ReplyKeyboardMarkup:
    return navigation_reply_keyboard()


def likes_nav_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=NAV_DISCOVER_LABEL),
                KeyboardButton(text=MAIN_MENU_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih aksi Likes You",
    )


def like_profile_nav_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=LIKE_PROFILE_LOVE_LABEL),
                KeyboardButton(text=LIKE_PROFILE_PASS_LABEL),
            ],
            [KeyboardButton(text=LIKE_PROFILE_BACK_LABEL)],
            [KeyboardButton(text=LIKE_PROFILE_HOME_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih aksi profil Like",
    )


def match_detail_nav_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=BACK_TO_LIST_LABEL),
                KeyboardButton(text=MAIN_MENU_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih navigasi match",
    )


def block_detail_nav_keyboard() -> ReplyKeyboardMarkup:
    return navigation_reply_keyboard(back_label=BACK_TO_LIST_LABEL)


def settings_nav_keyboard() -> ReplyKeyboardMarkup:
    return navigation_reply_keyboard()


def profile_keyboard() -> ReplyKeyboardMarkup:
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
        input_field_placeholder="Pilih menu profil",
    )


def username_required_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=USERNAME_CHECK_LABEL)]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Cek username Telegram",
    )


def back_to_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Menu Utama")]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Kembali ke menu utama",
    )


def next_actions_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Cari Profil")],
            [KeyboardButton(text="Menu Utama")],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih aksi berikutnya",
    )
