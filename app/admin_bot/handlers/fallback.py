"""Fallback handlers for unmatched Admin Bot updates."""

from __future__ import annotations

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.admin_bot.keyboards import admin_reply_keyboard
from app.admin_bot.states import (
    AdminMenuStates,
    AdminUserStates,
    AdminVerificationStates,
)

router = Router(name="admin_fallback")


@router.message()
async def handle_unknown_message(message: Message, state: FSMContext) -> None:
    current_state = await state.get_state()
    if current_state == AdminVerificationStates.waiting_rejection_reason.state:
        await message.answer(
            "Kirim alasan penolakan sebagai pesan teks, atau tekan Batal."
        )
        return
    if current_state == AdminUserStates.waiting_search.state:
        await message.answer(
            "Kirim Telegram ID atau nama profil, atau tekan Batal."
        )
        return
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})
    await message.answer(
        "Pesan tidak dikenal. Ketik angka 1-5 atau tekan tombol menu admin.",
        reply_markup=admin_reply_keyboard(),
    )


@router.callback_query()
async def handle_unknown_callback(callback: CallbackQuery) -> None:
    await callback.answer("Tombol sudah tidak berlaku.", show_alert=True)
