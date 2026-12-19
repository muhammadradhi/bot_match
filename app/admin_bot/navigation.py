"""Small navigation helpers shared by Admin Bot handlers."""

from __future__ import annotations

from aiogram import Bot
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from app.bot.utils.notifications import safe_delete_message


async def send_screen(
    bot: Bot,
    chat_id: int,
    text: str,
    keyboard: InlineKeyboardMarkup | None = None,
) -> Message:
    return await bot.send_message(chat_id=chat_id, text=text, reply_markup=keyboard)


async def replace_callback_screen(
    callback: CallbackQuery,
    text: str,
    keyboard: InlineKeyboardMarkup | None = None,
) -> Message:
    if isinstance(callback.message, Message):
        await safe_delete_message(callback.message)
    return await send_screen(callback.bot, callback.from_user.id, text, keyboard)
