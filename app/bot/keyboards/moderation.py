"""Keyboard builders for the block list and unblock confirmation."""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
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
            KeyboardButton(text="Menu Utama"),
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
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Buka Blokir",
                    callback_data=f"blocks:unblock_ask:{blocked_user_id}:{page}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Kembali ke Daftar",
                    callback_data=f"blocks:page:{page}",
                ),
                InlineKeyboardButton(
                    text="Menu Utama",
                    callback_data="menu:home",
                ),
            ],
        ]
    )


def unblock_confirm_keyboard(
    blocked_user_id: int, *, page: int
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Konfirmasi Unblock",
                    callback_data=f"blocks:unblock:{blocked_user_id}:{page}",
                ),
                InlineKeyboardButton(
                    text="Batal",
                    callback_data=f"blocks:view:{blocked_user_id}:{page}",
                ),
            ]
        ]
    )
