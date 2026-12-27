"""Keyboard builders for the block list and unblock confirmation."""

from __future__ import annotations

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from app.core.constants import (
    BACK_TO_LIST_LABEL,
    MAIN_MENU_LABEL,
    UNBLOCK_ASK_LABEL,
    UNBLOCK_CONFIRM_LABEL,
    WIZARD_CANCEL_LABEL,
)


def block_list_keyboard(
    items: list[tuple[int, str]],
    *,
    page: int,
    has_prev: bool,
    has_next: bool,
) -> ReplyKeyboardMarkup:
    numbers = [str(index) for index in range(1, len(items) + 1)]
    rows = [
        [KeyboardButton(text=number) for number in numbers[index : index + 2]]
        for index in range(0, len(numbers), 2)
    ]
    paging: list[KeyboardButton] = []
    if has_prev:
        paging.append(KeyboardButton(text="Sebelumnya"))
    if has_next:
        paging.append(KeyboardButton(text="Berikutnya"))
    if paging:
        rows.append(paging)
    rows.append(
        [
            KeyboardButton(text="Kembali"),
            KeyboardButton(text=MAIN_MENU_LABEL),
        ]
    )
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor pengguna",
    )


def blocked_user_detail_keyboard(
    blocked_user_id: int, *, page: int
) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=UNBLOCK_ASK_LABEL)],
            [
                KeyboardButton(text=BACK_TO_LIST_LABEL),
                KeyboardButton(text=MAIN_MENU_LABEL),
            ],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih aksi pengguna diblokir",
    )


def unblock_confirm_keyboard(
    blocked_user_id: int, *, page: int
) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=UNBLOCK_CONFIRM_LABEL),
                KeyboardButton(text=WIZARD_CANCEL_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Konfirmasi buka blokir",
    )
