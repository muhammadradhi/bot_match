"""Shared navigation helpers."""

from __future__ import annotations

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext

from app.bot.container import AppServices
from app.bot.keyboards.common import main_menu_keyboard
from app.bot.states.registration import MenuStates
from app.core.logging import get_logger
from app.database.models import User

logger = get_logger(__name__)


async def send_main_menu(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    user: User,
    *,
    state: FSMContext | None = None,
) -> bool:
    """Send the main menu to the user.

    Returns True if the message was sent successfully, False on failure.
    Errors are logged but not retried — a connection reset does not prove
    Telegram rejected the message, and retrying could create duplicates.
    """
    if state is not None:
        await state.set_state(MenuStates.main)
        await state.set_data({})
    text = (
        f"<b>Menu Utama {app.settings.app_name}</b>\n\n"
        "Pilih menu di bawah ini (ketik angka 1-8 atau tekan tombol):\n"
        "1. Cari Profil — temukan teman baru sesuai preferensi kamu\n"
        "2. Filter Pencarian — atur fakultas, angkatan, gender, dan preferensi\n"
        "3. Profil Saya — lihat dan edit profil\n"
        "4. Match Saya — lihat daftar match\n"
        "5. Likes You — lihat yang sudah Like kamu\n"
        "6. Daftar Blokir — lihat dan buka blokir pengguna\n"
        "7. Pengaturan — visibilitas discovery dan hapus akun\n"
        "8. Hubungi Admin — laporkan bug, kendala, saran, atau pertanyaan"
    )
    try:
        await bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=main_menu_keyboard(),
        )
        return True
    except TelegramAPIError as exc:
        logger.warning(
            "send_main_menu_failed",
            extra={"chat_id": chat_id, "error_type": type(exc).__name__},
        )
        return False
