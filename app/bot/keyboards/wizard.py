"""Keyboards for the profile creation wizard and profile editing."""

from __future__ import annotations

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from app.core.constants import (
    BACK_TO_PREVIEW_LABEL,
    BACK_TO_PROFILE_LABEL,
    EDIT_WIZARD_LABEL,
    PROFILE_FIELD_LABELS,
    WIZARD_CANCEL_LABEL,
    WIZARD_SAVE_LABEL,
)


def wizard_preview_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=WIZARD_SAVE_LABEL),
                KeyboardButton(text=EDIT_WIZARD_LABEL),
                KeyboardButton(text=WIZARD_CANCEL_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Periksa profil lalu pilih aksi",
    )


def wizard_pick_keyboard() -> ReplyKeyboardMarkup:
    rows = [
        [
            KeyboardButton(text=PROFILE_FIELD_LABELS[field])
            for field in ("photo", "gender", "name")
        ],
        [
            KeyboardButton(text=PROFILE_FIELD_LABELS[field])
            for field in ("year", "faculty")
        ],
        [
            KeyboardButton(text=PROFILE_FIELD_LABELS[field])
            for field in ("description", "preference")
        ],
        [KeyboardButton(text=BACK_TO_PREVIEW_LABEL)],
        [KeyboardButton(text=WIZARD_CANCEL_LABEL)],
    ]
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih data yang ingin diubah",
    )


def edit_menu_keyboard() -> ReplyKeyboardMarkup:
    rows = [
        [
            KeyboardButton(text=PROFILE_FIELD_LABELS[field])
            for field in ("photo", "gender", "name")
        ],
        [
            KeyboardButton(text=PROFILE_FIELD_LABELS[field])
            for field in ("year", "faculty")
        ],
        [
            KeyboardButton(text=PROFILE_FIELD_LABELS[field])
            for field in ("description", "preference")
        ],
        [KeyboardButton(text=BACK_TO_PROFILE_LABEL)],
    ]
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih data yang ingin diubah",
    )
