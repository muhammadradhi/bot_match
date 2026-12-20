"""Fallback handlers for unmatched messages and stale callbacks."""

from __future__ import annotations

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.keyboards.common import back_to_menu_keyboard
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.username_gate import has_valid_username, send_username_required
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
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    current_state = await state.get_state()
    if current_state is not None:
        await message.answer(
            "Gunakan tombol pada pesan sebelumnya, atau ketik /start untuk memulai ulang.",
            reply_markup=back_to_menu_keyboard(),
        )
        return
    if not await app.verification_service.is_approved(user.id):
        await message.answer(
            "Akun kamu belum terverifikasi Campus Outfit. Ketik /start untuk melihat "
            "status verifikasi."
        )
        return
    if await app.profile_service.get_profile(user.id) is None:
        await message.answer("Silakan ketik /start untuk melengkapi profil kamu.")
        return
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.callback_query()
async def handle_stale_callback(callback: CallbackQuery) -> None:
    await callback.answer("Tombol ini sudah tidak berlaku.", show_alert=False)
