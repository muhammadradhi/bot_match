"""Fallback handlers for unmatched messages and stale callbacks."""

from __future__ import annotations

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.states.registration import ProfileWizardStates
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.profile_flow import (
    continue_wizard,
    start_wizard,
    validate_step_value,
)
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import GLOBAL_NAVIGATION_LABELS, MAX_PHOTO_BYTES
from app.core.exceptions import ValidationError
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
            "Gunakan tombol pada pesan sebelumnya, atau ketik /start untuk memulai ulang."
        )
        return
    if not await app.verification_service.is_approved(user.id):
        await message.answer(
            "Akun kamu belum terverifikasi Campus Outfit. Ketik /start untuk melihat "
            "status verifikasi."
        )
        return
    if await app.profile_service.get_profile(user.id) is None:
        # The Admin Bot approves verification in a separate process, so the
        # Public Bot FSM state may be missing when the user replies to the
        # onboarding prompt. Resume the wizard from the actual message.
        if message.photo:
            largest = message.photo[-1]
            if (
                largest.file_size is not None
                and largest.file_size > MAX_PHOTO_BYTES
            ):
                await state.set_state(ProfileWizardStates.waiting_photo)
                await state.set_data({"current_step": "photo"})
                await message.answer("Ukuran foto maksimal 5 MB.")
                return
            try:
                file_id = validate_step_value("photo", largest.file_id, app)
            except ValidationError as exc:
                await message.answer(str(exc))
                return
            await state.set_state(ProfileWizardStates.waiting_photo)
            await state.set_data({"current_step": "photo", "photo_file_id": file_id})
            await continue_wizard(message.bot, message.chat.id, state, app)
            return
        await start_wizard(message.bot, message.chat.id, state, app)
        return
    nav_label = (message.text or "").strip()
    if nav_label in GLOBAL_NAVIGATION_LABELS:
        from app.bot.handlers.navigation import dispatch_navigation_label

        await dispatch_navigation_label(message, state, user, app, nav_label)
        return
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.callback_query()
async def handle_stale_callback(callback: CallbackQuery) -> None:
    await callback.answer("Tombol ini sudah tidak berlaku.", show_alert=False)
