"""Small navigation helpers shared by Admin Bot handlers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardMarkup

from app.admin_bot.keyboards import login_keyboard

if TYPE_CHECKING:
    from app.admin_bot.auth import AdminAuthService


async def send_screen(
    bot: Bot,
    chat_id: int,
    text: str,
    keyboard: ReplyKeyboardMarkup | None = None,
) -> Message:
    return await bot.send_message(chat_id=chat_id, text=text, reply_markup=keyboard)


async def send_plain_screen(
    bot: Bot,
    chat_id: int,
    text: str,
    keyboard: ReplyKeyboardMarkup | None = None,
) -> Message:
    """Send text with parsing disabled so user-authored content stays verbatim."""
    return await bot.send_message(
        chat_id=chat_id,
        text=text,
        parse_mode=None,
        reply_markup=keyboard,
    )


async def replace_callback_screen(
    callback: CallbackQuery,
    text: str,
    keyboard: ReplyKeyboardMarkup | None = None,
) -> Message:
    # Navigation history must stay visible: send a new screen instead of
    # deleting the previous message.
    return await send_screen(callback.bot, callback.from_user.id, text, keyboard)


async def perform_admin_logout(
    bot: Bot,
    chat_id: int,
    admin_telegram_id: int,
    admin_auth: AdminAuthService,
    state: FSMContext,
) -> None:
    await admin_auth.logout(admin_telegram_id)
    await state.clear()
    await bot.send_message(
        chat_id,
        "Logout berhasil. Sesi admin telah diakhiri.\n\nKirim /login untuk masuk kembali.",
        reply_markup=login_keyboard(),
    )
