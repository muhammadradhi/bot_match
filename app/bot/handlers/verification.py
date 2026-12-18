"""Institutional email OTP verification handlers."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.container import AppServices
from app.bot.states.registration import VerificationStates
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.profile_flow import start_wizard
from app.core.exceptions import (
    EmailAlreadyRegistered,
    EmailDeliveryError,
    EmailDomainNotAllowed,
    InvalidOtp,
    OtpRequestTooSoon,
    TelMatchError,
    UserNotFound,
    ValidationError,
)
from app.database.models import User

router = Router(name="verification")


def otp_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Kirim Ulang Kode", callback_data="verify:resend")],
            [InlineKeyboardButton(text="Ganti Email", callback_data="verify:change_email")],
        ]
    )


def _domain_hint(app: AppServices) -> str:
    domains = ", ".join(app.settings.allowed_email_domains)
    return f"Gunakan email dengan domain: {domains}."


@router.message(VerificationStates.waiting_email, F.text)
async def handle_email(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    email = message.text.strip()
    try:
        await app.auth_service.request_email_verification(user.telegram_id, email)
    except EmailDomainNotAllowed:
        await message.answer(_domain_hint(app))
        return
    except EmailAlreadyRegistered:
        await message.answer("Email tersebut sudah terdaftar pada akun lain. Gunakan email lain.")
        return
    except OtpRequestTooSoon as exc:
        await message.answer(str(exc))
        return
    except EmailDeliveryError:
        await message.answer("Gagal mengirim email verifikasi. Coba lagi beberapa saat lagi.")
        return
    except (ValidationError, UserNotFound) as exc:
        await message.answer(str(exc))
        return
    except TelMatchError as exc:
        await message.answer(str(exc))
        return

    await state.set_state(VerificationStates.waiting_otp)
    await state.set_data({"pending_email": email.lower()})
    await message.answer(
        "Kode verifikasi (6 digit) telah dikirim ke email kamu.\n"
        "Silakan kirim kode tersebut di sini.",
        reply_markup=otp_keyboard(),
    )


@router.message(VerificationStates.waiting_otp, F.text)
async def handle_otp(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    otp = message.text.strip()
    try:
        verified = await app.auth_service.verify_email(user.telegram_id, otp)
    except InvalidOtp as exc:
        await message.answer(str(exc))
        return
    except EmailAlreadyRegistered as exc:
        await message.answer(str(exc))
        await state.set_state(VerificationStates.waiting_email)
        await state.set_data({})
        return
    except (ValidationError, UserNotFound, TelMatchError) as exc:
        await message.answer(str(exc))
        return

    await state.clear()
    profile = await app.profile_service.get_profile(verified.id)
    if profile is None:
        await message.answer("Email berhasil diverifikasi. Sekarang lengkapi profil kamu.")
        await start_wizard(message.bot, message.chat.id, state, app)
        return
    await message.answer("Email berhasil diverifikasi.")
    await send_main_menu(message.bot, message.chat.id, app, verified)


@router.callback_query(F.data == "verify:resend")
async def handle_resend(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    data = await state.get_data()
    email = data.get("pending_email")
    if not email:
        await callback.answer("Mulai ulang dengan /start.", show_alert=True)
        return
    try:
        await app.auth_service.request_email_verification(user.telegram_id, str(email))
    except OtpRequestTooSoon as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    except EmailDomainNotAllowed:
        await callback.answer(_domain_hint(app), show_alert=True)
        return
    except EmailDeliveryError:
        await callback.answer("Gagal mengirim email. Coba lagi nanti.", show_alert=True)
        return
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("Kode verifikasi baru telah dikirim.")


@router.callback_query(F.data == "verify:change_email")
async def handle_change_email(callback: CallbackQuery, state: FSMContext, app: AppServices) -> None:
    await state.set_state(VerificationStates.waiting_email)
    await state.set_data({})
    if isinstance(callback.message, Message):
        await callback.message.answer("Kirim alamat email kampus kamu yang baru.")
    else:
        await callback.bot.send_message(
            callback.from_user.id, "Kirim alamat email kampus kamu yang baru."
        )
    await callback.answer()


@router.message(VerificationStates.waiting_email)
async def handle_email_non_text(message: Message) -> None:
    await message.answer("Kirim alamat email dalam bentuk teks.")


@router.message(VerificationStates.waiting_otp)
async def handle_otp_non_text(message: Message) -> None:
    await message.answer("Kirim kode OTP berupa 6 digit angka dalam bentuk teks.")
