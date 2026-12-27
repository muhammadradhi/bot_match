"""Settings: discovery visibility and account deletion."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.keyboards.discovery import delete_account_confirm_keyboard, settings_keyboard
from app.bot.keyboards.reply import post_delete_keyboard
from app.bot.states.registration import MenuStates
from app.bot.utils.navigation import send_main_menu
from app.core.constants import DELETE_ACCOUNT_CONFIRM_LABEL, WIZARD_CANCEL_LABEL
from app.core.exceptions import TelMatchError
from app.database.models import User

router = Router(name="settings")


async def show_settings(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    *,
    state: FSMContext,
) -> None:
    await state.set_state(MenuStates.settings)
    await state.set_data({})
    status_text = "Aktif" if user.discovery_enabled else "Nonaktif"
    toggle_label = "Sembunyikan" if user.discovery_enabled else "Tampilkan"
    await bot.send_message(
        chat_id,
        "<b>Pengaturan</b>\n\n"
        f"Visibilitas discovery: <b>{status_text}</b>\n\n"
        f"1. {toggle_label} di Discovery\n"
        "2. Hapus Akun\n"
        "3. Menu Utama\n\n"
        "Saat discovery nonaktif, profilmu tidak muncul dan tidak menerima like baru. "
        "Username Telegram hanya terlihat oleh pasangan match aktif.",
        reply_markup=settings_keyboard(discovery_enabled=user.discovery_enabled),
    )


@router.callback_query(F.data == "menu:settings")
async def handle_settings_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    await callback.answer()
    await show_settings(
        callback.bot, callback.from_user.id, user, app, state=state
    )


@router.callback_query(F.data == "settings:toggle_discovery")
async def handle_toggle_discovery(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    try:
        updated = await app.profile_service.set_discovery_enabled(
            user.id, not user.discovery_enabled
        )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("Pengaturan disimpan.")
    await show_settings(
        callback.bot, callback.from_user.id, updated, app, state=state
    )


async def _send_delete_confirmation(
    bot: Bot, chat_id: int, state: FSMContext
) -> None:
    await state.set_state(MenuStates.delete_confirm)
    await state.set_data({})
    await bot.send_message(
        chat_id,
        "Hapus akun? Semua data profil, pengajuan verifikasi Campus Outfit, like, match, "
        "blokir, dan laporan milik akun ini akan dihapus permanen.\n\n"
        "Pilih <b>Ya, Hapus Akun</b> untuk melanjutkan atau <b>Batal</b>.",
        reply_markup=delete_account_confirm_keyboard(),
    )


async def _delete_account(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    state: FSMContext,
) -> str | None:
    try:
        await app.auth_service.delete_account(user.telegram_id)
    except TelMatchError as exc:
        return str(exc)
    await state.clear()
    await bot.send_message(
        chat_id,
        "Akun kamu beserta datanya telah dihapus secara permanen.\n\n"
        "Pilih <b>Buat Akun Baru</b> untuk mendaftar lagi dari awal atau "
        "<b>Nanti Saja</b> jika belum ingin menggunakan TelMatch lagi. "
        "Kamu juga dapat memulai kapan saja dengan /start.",
        reply_markup=post_delete_keyboard(),
    )
    return None


@router.callback_query(F.data == "settings:delete_ask")
async def handle_delete_ask(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await _send_delete_confirmation(callback.bot, callback.from_user.id, state)


@router.callback_query(F.data == "settings:delete_confirm")
async def handle_delete_confirm(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    error = await _delete_account(
        callback.bot, callback.from_user.id, user, app, state
    )
    if error:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer("Akun dihapus.")


@router.message(MenuStates.delete_confirm, F.text == DELETE_ACCOUNT_CONFIRM_LABEL)
async def handle_delete_confirm_text(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    error = await _delete_account(
        message.bot, message.chat.id, user, app, state
    )
    if error:
        await message.answer(error)
        return


@router.message(MenuStates.delete_confirm, F.text == WIZARD_CANCEL_LABEL)
async def handle_delete_cancel_text(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await show_settings(
        message.bot, message.chat.id, user, app, state=state
    )


async def _toggle_discovery(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    state: FSMContext,
) -> None:
    try:
        updated = await app.profile_service.set_discovery_enabled(
            user.id, not user.discovery_enabled
        )
    except TelMatchError:
        await bot.send_message(chat_id, "Pengaturan gagal disimpan. Coba lagi.")
        return
    await show_settings(bot, chat_id, updated, app, state=state)


@router.message(MenuStates.settings, F.text == "1")
async def handle_settings_toggle_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await _toggle_discovery(message.bot, message.chat.id, user, app, state)


@router.message(MenuStates.settings, F.text == "2")
async def handle_settings_delete_number(
    message: Message,
    state: FSMContext,
) -> None:
    await _send_delete_confirmation(message.bot, message.chat.id, state)


@router.message(MenuStates.settings, F.text == "3")
async def handle_settings_menu_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)
