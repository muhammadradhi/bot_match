"""Small navigation helpers shared by Admin Bot handlers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardMarkup,
)

from app.admin_bot.keyboards import login_keyboard
from app.bot.keyboards.reply import remove_keyboard

if TYPE_CHECKING:
    from app.admin_bot.auth import AdminAuthService


async def send_screen(
    bot: Bot,
    chat_id: int,
    text: str,
    keyboard: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None,
) -> Message:
    return await bot.send_message(chat_id=chat_id, text=text, reply_markup=keyboard)


async def replace_callback_screen(
    callback: CallbackQuery,
    text: str,
    keyboard: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None,
) -> Message:
    # Navigation history must stay visible: send a new screen instead of
    # deleting the previous message.
    return await send_screen(callback.bot, callback.from_user.id, text, keyboard)


async def hide_reply_keyboard(bot: Bot, chat_id: int) -> None:
    await bot.send_message(
        chat_id,
        "Menu admin disembunyikan sementara.",
        reply_markup=remove_keyboard(),
    )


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
        "Logout berhasil. Sesi admin telah diakhiri.\n\n"
        "Kirim /login untuk masuk kembali.",
        reply_markup=login_keyboard(),
    )
