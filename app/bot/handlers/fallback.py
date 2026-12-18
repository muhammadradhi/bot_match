"""Fallback handlers for unmatched messages and stale callbacks."""

from __future__ import annotations

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.utils.navigation import send_main_menu
from app.database.models import User

router = Router(name="fallback")


@router.message()
async def handle_unmatched_message(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        return
    current_state = await state.get_state()
    if current_state is not None:
        await message.answer(
            "Gunakan tombol pada pesan sebelumnya, atau ketik /start untuk memulai ulang."
        )
        return
    if not user.email_verified:
        await message.answer("Silakan mulai dengan /start untuk verifikasi email.")
        return
    if await app.profile_service.get_profile(user.id) is None:
        await message.answer("Silakan ketik /start untuk melengkapi profil kamu.")
        return
    await send_main_menu(message.bot, message.chat.id, app, user)


@router.callback_query()
async def handle_stale_callback(callback: CallbackQuery) -> None:
    await callback.answer("Tombol ini sudah tidak berlaku.", show_alert=False)
