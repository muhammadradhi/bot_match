"""Shared navigation helpers."""

from __future__ import annotations

from aiogram import Bot
from aiogram.fsm.context import FSMContext

from app.bot.container import AppServices
from app.bot.keyboards.common import main_menu_keyboard
from app.bot.states.registration import MenuStates
from app.database.models import User


async def send_main_menu(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    user: User,
    *,
    state: FSMContext | None = None,
) -> None:
    if state is not None:
        await state.set_state(MenuStates.main)
        await state.set_data({})
    text = (
        f"<b>Menu Utama {app.settings.app_name}</b>\n\n"
        "Pilih menu di bawah ini (ketik angka 1-7 atau tekan tombol):\n"
        "1. Cari Profil — temukan teman baru sesuai preferensi kamu\n"
        "2. Filter Pencarian — atur fakultas, angkatan, gender, dan preferensi\n"
        "3. Profil Saya — lihat dan edit profil\n"
        "4. Match Saya — lihat daftar match\n"
        "5. Likes You — lihat yang sudah Like kamu\n"
        "6. Daftar Blokir — lihat dan buka blokir pengguna\n"
        "7. Pengaturan — visibilitas discovery dan hapus akun"
    )
    await bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=main_menu_keyboard(),
    )
