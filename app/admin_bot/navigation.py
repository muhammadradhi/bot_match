"""Small navigation helpers shared by Admin Bot handlers."""

from __future__ import annotations

from aiogram import Bot
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message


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
    # Navigation history must stay visible: send a new screen instead of
    # deleting the previous message.
    return await send_screen(callback.bot, callback.from_user.id, text, keyboard)
