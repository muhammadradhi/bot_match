"""Telegram username requirement messaging and checks."""

from __future__ import annotations

from aiogram import Bot

from app.bot.keyboards.common import username_required_keyboard
from app.bot.keyboards.reply import remove_keyboard
from app.modules.authentication.service import normalize_telegram_username

USERNAME_REQUIRED_TEXT = (
    "<b>Username Telegram Dibutuhkan</b>\n\n"
    "TelMatch mewajibkan setiap pengguna memiliki username Telegram agar kedua "
    "pengguna selalu memiliki jalur komunikasi setelah Match.\n\n"
    "Cara mengatur username:\n"
    "1. Buka pengaturan profil Telegram.\n"
    "2. Pilih Username.\n"
    "3. Buat username lalu simpan.\n"
    "4. Kembali ke sini dan tekan <b>Cek Username Lagi</b>.\n\n"
    "Username tidak ditampilkan saat discovery dan hanya terlihat oleh pasangan "
    "Match yang masih aktif."
)


def has_valid_username(username: str | None) -> bool:
    return normalize_telegram_username(username) is not None


async def send_username_required(bot: Bot, chat_id: int) -> None:
    await bot.send_message(
        chat_id=chat_id,
        text="Memeriksa username Telegram...",
        reply_markup=remove_keyboard(),
    )
    await bot.send_message(
        chat_id=chat_id,
        text=USERNAME_REQUIRED_TEXT,
        reply_markup=username_required_keyboard(),
    )
