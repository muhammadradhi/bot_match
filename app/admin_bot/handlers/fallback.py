"""Fallback handlers for unmatched Admin Bot updates."""

from __future__ import annotations

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.admin_bot.keyboards import main_menu_keyboard
from app.admin_bot.states import AdminMenuStates

router = Router(name="admin_fallback")


@router.message()
async def handle_unknown_message(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})
    await message.answer(
        "Pesan tidak dikenal. Ketik angka 1-5 atau tekan tombol menu admin:",
        reply_markup=main_menu_keyboard(),
    )


@router.callback_query()
async def handle_unknown_callback(
    callback: CallbackQuery, state: FSMContext
) -> None:
    await state.clear()
    await callback.answer("Tombol sudah tidak berlaku.", show_alert=True)
