"""Common keyboard builders."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu_keyboard(*, is_admin: bool = False) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text="Cari Profil", callback_data="menu:discover"),
            InlineKeyboardButton(text="Profil Saya", callback_data="menu:profile"),
        ],
        [
            InlineKeyboardButton(text="Match Saya", callback_data="menu:matches"),
            InlineKeyboardButton(text="Pengaturan", callback_data="menu:settings"),
        ],
    ]
    if is_admin:
        rows.append([InlineKeyboardButton(text="Panel Admin", callback_data="admin:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_to_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Kembali ke Menu", callback_data="menu:home")]]
    )


def back_keyboard(callback_data: str, label: str = "Kembali") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, callback_data=callback_data)]]
    )
