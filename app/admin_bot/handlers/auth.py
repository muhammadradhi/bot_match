"""Admin Bot login and logout commands."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.admin_bot.auth import AdminAuthError, AdminAuthService
from app.admin_bot.handlers.menu import send_admin_menu
from app.admin_bot.keyboards import login_cancel_keyboard, login_keyboard
from app.admin_bot.navigation import perform_admin_logout
from app.core.constants import LOGIN_ADMIN_LABEL

router = Router(name="admin_auth")

_LOGIN_PROMPT = (
    "<b>Login Admin @TMADMN_bot</b>\n\n"
    "Kirim kata sandi admin sebagai pesan teks. "
    "Pesan kata sandi akan dihapus otomatis setelah diverifikasi.\n\n"
    "Ketik /cancel atau tekan Batal Login untuk membatalkan."
)


@router.message(Command("start", "login", "auth"))
async def handle_login_command(
    message: Message,
    state: FSMContext,
    admin_telegram_id: int,
    admin_auth: AdminAuthService,
) -> None:
    if await admin_auth.is_authenticated(admin_telegram_id):
        await send_admin_menu(message.bot, message.chat.id, state)
        return
    try:
        await admin_auth.start_login(admin_telegram_id)
    except AdminAuthError as exc:
        await message.answer(str(exc), reply_markup=login_keyboard())
        return
    await state.clear()
    await message.answer(_LOGIN_PROMPT, reply_markup=login_cancel_keyboard())


@router.message(Command("logout"))
async def handle_logout_command(
    message: Message,
    state: FSMContext,
    admin_telegram_id: int,
    admin_auth: AdminAuthService,
) -> None:
    await perform_admin_logout(
        message.bot, message.chat.id, admin_telegram_id, admin_auth, state
    )


@router.message(F.text == LOGIN_ADMIN_LABEL)
async def handle_login_admin_text(
    message: Message,
    state: FSMContext,
    admin_telegram_id: int,
    admin_auth: AdminAuthService,
) -> None:
    if await admin_auth.is_authenticated(admin_telegram_id):
        await send_admin_menu(message.bot, message.chat.id, state)
        return
    try:
        await admin_auth.start_login(admin_telegram_id)
    except AdminAuthError as exc:
        await message.answer(str(exc), reply_markup=login_keyboard())
        return
    await state.clear()
    await message.answer(_LOGIN_PROMPT, reply_markup=login_cancel_keyboard())


@router.callback_query(F.data == "adm:logout")
async def handle_logout_callback(
    callback: CallbackQuery,
    state: FSMContext,
    admin_telegram_id: int,
    admin_auth: AdminAuthService,
) -> None:
    await callback.answer("Logout berhasil.")
    await perform_admin_logout(
        callback.bot, callback.from_user.id, admin_telegram_id, admin_auth, state
    )
