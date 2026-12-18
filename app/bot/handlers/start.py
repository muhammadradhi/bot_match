"""/start command and onboarding routing."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.states.registration import VerificationStates
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.notifications import safe_delete_message
from app.bot.utils.profile_flow import start_wizard
from app.database.models import User

router = Router(name="start")


async def route_onboarding(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if not user.email_verified:
        current = await state.get_state()
        if current == VerificationStates.waiting_otp.state:
            await bot.send_message(
                chat_id,
                "Kamu sedang menunggu verifikasi email. Masukkan 6 digit kode OTP "
                "yang sudah dikirim ke email kamu.",
            )
            return
        await state.set_state(VerificationStates.waiting_email)
        await state.set_data({})
        await bot.send_message(
            chat_id,
            "<b>Selamat datang di TelMatch!</b>\n\n"
            "TelMatch hanya untuk mahasiswa dengan email institusi yang terdaftar.\n"
            "Silakan kirim alamat email kampus kamu untuk menerima kode verifikasi (OTP).",
        )
        return

    profile = await app.profile_service.get_profile(user.id)
    if profile is None:
        await start_wizard(bot, chat_id, state, app)
        return

    await state.clear()
    await send_main_menu(bot, chat_id, app, user)


@router.message(CommandStart())
async def handle_start(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    await route_onboarding(message.bot, message.chat.id, state, user, app)


@router.callback_query(F.data == "menu:home")
async def handle_main_menu(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await safe_delete_message(callback.message)
    await route_onboarding(callback.bot, callback.from_user.id, state, user, app)
