"""Common keyboard builders."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1. Cari Profil", callback_data="menu:discover"),
                InlineKeyboardButton(
                    text="2. Filter Pencarian", callback_data="menu:filters"
                ),
            ],
            [
                InlineKeyboardButton(text="3. Profil Saya", callback_data="menu:profile"),
                InlineKeyboardButton(text="4. Match Saya", callback_data="menu:matches"),
            ],
            [
                InlineKeyboardButton(
                    text="5. Likes You", callback_data="menu:likes"
                ),
                InlineKeyboardButton(text="6. Daftar Blokir", callback_data="menu:blocks"),
            ],
            [InlineKeyboardButton(text="7. Pengaturan", callback_data="menu:settings")],
            [InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")],
        ]
    )


def username_required_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Cek Username Lagi", callback_data="username:check"
                )
            ]
        ]
    )


def back_to_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")]
        ]
    )


def next_actions_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1. Cari Profil", callback_data="menu:discover"),
                InlineKeyboardButton(
                    text="2. Filter Pencarian", callback_data="menu:filters"
                ),
            ],
            [InlineKeyboardButton(text="5. Likes You", callback_data="menu:likes")],
            [InlineKeyboardButton(text="Menu Utama", callback_data="menu:home")],
        ]
    )


def back_keyboard(callback_data: str, label: str = "Kembali") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, callback_data=callback_data)]]
    )
