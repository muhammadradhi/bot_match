"""Settings: discovery visibility and account deletion."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.keyboards.discovery import delete_account_confirm_keyboard, settings_keyboard
from app.bot.utils.notifications import safe_delete_message
from app.core.exceptions import TelMatchError
from app.database.models import User

router = Router(name="settings")


async def _delete_callback_message(callback: CallbackQuery) -> None:
    if isinstance(callback.message, Message):
        await safe_delete_message(callback.message)


async def show_settings(bot: Bot, chat_id: int, user: User, app: AppServices) -> None:
    status_text = "Aktif" if user.discovery_enabled else "Nonaktif"
    await bot.send_message(
        chat_id,
        "<b>Pengaturan</b>\n\n"
        f"Visibilitas discovery: <b>{status_text}</b>\n\n"
        "Saat discovery dinonaktifkan, profil kamu tidak muncul di discovery dan "
        "tidak menerima like baru. Profil tetap tersimpan dan bisa diaktifkan kembali.\n\n"
        "Username Telegram ditampilkan otomatis hanya ke pasangan match yang aktif. "
        "Email, nomor telepon, dan Telegram ID tidak pernah ditampilkan ke pengguna lain. "
        "Unmatch atau Blokir langsung menyembunyikan kontak tersebut.",
        reply_markup=settings_keyboard(discovery_enabled=user.discovery_enabled),
    )


@router.callback_query(F.data == "menu:settings")
async def handle_settings_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    await callback.answer()
    await _delete_callback_message(callback)
    await show_settings(callback.bot, callback.from_user.id, user, app)


@router.callback_query(F.data == "settings:toggle_discovery")
async def handle_toggle_discovery(callback: CallbackQuery, user: User, app: AppServices) -> None:
    try:
        updated = await app.profile_service.set_discovery_enabled(
            user.id, not user.discovery_enabled
        )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("Pengaturan disimpan.")
    await _delete_callback_message(callback)
    await show_settings(callback.bot, callback.from_user.id, updated, app)


@router.callback_query(F.data == "settings:delete_ask")
async def handle_delete_ask(callback: CallbackQuery) -> None:
    await callback.answer()
    await _delete_callback_message(callback)
    await callback.bot.send_message(
        callback.from_user.id,
        "Hapus akun? Semua data profil, pengajuan verifikasi Campus Outfit, like, match, "
        "blokir, dan laporan milik akun ini akan dihapus permanen.",
        reply_markup=delete_account_confirm_keyboard(),
    )


@router.callback_query(F.data == "settings:delete_confirm")
async def handle_delete_confirm(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    try:
        await app.auth_service.delete_account(user.telegram_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await state.clear()
    await callback.answer("Akun dihapus.")
    await _delete_callback_message(callback)
    await callback.bot.send_message(
        callback.from_user.id,
        "Akun kamu beserta datanya telah dihapus secara permanen.",
    )
