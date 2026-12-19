"""Keyboard builders for the block list and unblock confirmation."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def block_list_keyboard(
    items: list[tuple[int, str]],
    *,
    page: int,
    has_prev: bool,
    has_next: bool,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for index, (user_id, name) in enumerate(items, start=1):
        label = name if len(name) <= 38 else name[:37] + "…"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{index}. {label}",
                    callback_data=f"blocks:view:{user_id}:{page}",
                )
            ]
        )
    paging: list[InlineKeyboardButton] = []
    if has_prev:
        paging.append(
            InlineKeyboardButton(text="Sebelumnya", callback_data=f"blocks:page:{page - 1}")
        )
    if has_next:
        paging.append(
            InlineKeyboardButton(text="Berikutnya", callback_data=f"blocks:page:{page + 1}")
        )
    if paging:
        rows.append(paging)
    rows.append(
        [
            InlineKeyboardButton(text="Kembali", callback_data="menu:home"),
            InlineKeyboardButton(text="Menu Utama", callback_data="menu:home"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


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
                    text="Kembali ke Daftar", callback_data=f"blocks:page:{page}"
                ),
                InlineKeyboardButton(text="Menu Utama", callback_data="menu:home"),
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
