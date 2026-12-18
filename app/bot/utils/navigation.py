"""Shared navigation helpers."""

from __future__ import annotations

from aiogram import Bot

from app.bot.container import AppServices
from app.bot.keyboards.common import main_menu_keyboard
from app.database.models import User


async def send_main_menu(bot: Bot, chat_id: int, app: AppServices, user: User) -> None:
    text = (
        f"<b>Menu Utama {app.settings.app_name}</b>\n\n"
        "Pilih menu di bawah ini:\n"
        "- Cari Profil: temukan teman baru sesuai preferensi kamu\n"
        "- Profil Saya: lihat dan edit profil\n"
        "- Match Saya: lihat daftar match\n"
        "- Pengaturan: visibilitas discovery dan hapus akun"
    )
    await bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=main_menu_keyboard(is_admin=app.settings.is_admin(user.telegram_id)),
    )
