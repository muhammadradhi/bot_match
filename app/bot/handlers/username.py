"""Username requirement gate callback ('Cek Username Lagi')."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from app.bot.container import AppServices
from app.bot.handlers.start import route_onboarding
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.database.models import User

router = Router(name="username")


@router.callback_query(F.data == "username:check")
async def handle_username_check(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if not has_valid_username(user.telegram_username):
        await callback.answer(
            "Username Telegram belum terdeteksi. Atur username di Telegram Settings "
            "lalu coba lagi.",
            show_alert=True,
        )
        await send_username_required(callback.bot, callback.from_user.id)
        return
    await callback.answer("Username Telegram terdeteksi.")
    await route_onboarding(callback.bot, callback.from_user.id, state, user, app)
