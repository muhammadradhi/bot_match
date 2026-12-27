"""Server-side Admin Bot authorization, password login, and session gating."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.admin_bot.auth import AdminAuthService
from app.admin_bot.keyboards import admin_reply_keyboard, login_keyboard
from app.admin_bot.states import AdminMenuStates
from app.bot.utils.notifications import safe_delete_message
from app.core.config import Settings
from app.core.constants import LOGIN_ADMIN_LABEL, LOGIN_CANCEL_LABEL
from app.core.logging import get_logger

logger = get_logger(__name__)

_PRIVATE_ONLY_TEXT = "Fitur admin hanya dapat digunakan di chat pribadi."
_DENIED_TEXT = "Akses ditolak."
_LOGIN_REQUIRED_TEXT = "Sesi admin belum masuk atau sudah berakhir. Kirim /login untuk masuk."
_LOGIN_COMMANDS = {"/start", "/login", "/auth"}
_CANCEL_COMMANDS = {"/cancel", "/batal"}


class AdminAuthorizationMiddleware(BaseMiddleware):
    def __init__(
        self, settings: Settings, auth_service: AdminAuthService | None = None
    ) -> None:
        self._settings = settings
        self._auth = auth_service or AdminAuthService(settings)

    @staticmethod
    async def _answer_callback(
        event: CallbackQuery, text: str, *, show_alert: bool = True
    ) -> None:
        try:
            await event.answer(text, show_alert=show_alert)
        except TelegramAPIError:
            logger.debug("admin_callback_answer_failed")

    @staticmethod
    async def _answer_message(event: Message, text: str) -> None:
        try:
            await event.answer(text)
        except TelegramAPIError:
            logger.debug("admin_message_answer_failed")

    @staticmethod
    def _command(text: str) -> str:
        stripped = text.strip()
        if not stripped.startswith("/"):
            return ""
        return stripped.split(maxsplit=1)[0].split("@", 1)[0].lower()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        telegram_user = data.get("event_from_user")
        if telegram_user is None:
            telegram_user = getattr(event, "from_user", None)
        if telegram_user is None or telegram_user.is_bot:
            return None

        if isinstance(event, Message):
            if event.chat.type != "private":
                await self._answer_message(event, _PRIVATE_ONLY_TEXT)
                return None
        elif isinstance(event, CallbackQuery):
            chat = getattr(getattr(event, "message", None), "chat", None)
            if getattr(chat, "type", None) != "private":
                await self._answer_callback(event, _PRIVATE_ONLY_TEXT)
                return None
        else:
            return None

        if not self._settings.is_admin(telegram_user.id):
            if isinstance(event, CallbackQuery):
                await self._answer_callback(event, _DENIED_TEXT)
            else:
                await self._answer_message(event, _DENIED_TEXT)
            logger.info(
                "admin_access_denied",
                extra={"telegram_id": telegram_user.id},
            )
            return None

        telegram_id = telegram_user.id
        data["admin_telegram_id"] = telegram_id

        if isinstance(event, CallbackQuery):
            if not await self._auth.is_authenticated(telegram_id):
                await self._answer_callback(event, _LOGIN_REQUIRED_TEXT)
                return None
            return await handler(event, data)

        if not isinstance(event, Message):
            return None

        text = event.text or ""
        command = self._command(text)

        if await self._auth.is_pending_login(telegram_id):
            if command in _CANCEL_COMMANDS or text.strip() == LOGIN_CANCEL_LABEL:
                await self._auth.cancel_login(telegram_id)
                await event.answer(
                    "Login dibatalkan. Kirim /login untuk mencoba lagi.",
                    reply_markup=login_keyboard(),
                )
                return None
            if command in _LOGIN_COMMANDS:
                await self._auth.cancel_login(telegram_id)
            else:
                if event.text is None or not text.strip():
                    await event.answer(
                        "Kirim kata sandi berupa teks, atau kirim /cancel untuk membatalkan."
                    )
                    return None
                ok, message = await self._auth.submit_password(telegram_id, text)
                await safe_delete_message(event)
                if ok:
                    logger.info(
                        "admin_login_completed",
                        extra={"telegram_id": telegram_id},
                    )
                    fsm_state = data.get("state")
                    if fsm_state is not None:
                        await fsm_state.set_state(AdminMenuStates.main)
                        await fsm_state.set_data({})
                    from app.admin_bot.handlers.menu import admin_menu_text

                    await event.answer(
                        "Login berhasil.\n\n" + admin_menu_text(),
                        reply_markup=admin_reply_keyboard(),
                    )
                    return None
                if await self._auth.is_pending_login(telegram_id):
                    await event.answer(
                        message
                        + "\n\nKirim kata sandi lagi atau /cancel untuk membatalkan."
                    )
                else:
                    await event.answer(
                        message
                        + "\n\nKirim /login untuk mencoba lagi setelahnya.",
                        reply_markup=login_keyboard(),
                    )
                return None

        if command in _LOGIN_COMMANDS or text.strip() == LOGIN_ADMIN_LABEL:
            return await handler(event, data)

        if not await self._auth.is_authenticated(telegram_id):
            await event.answer(
                _LOGIN_REQUIRED_TEXT, reply_markup=login_keyboard()
            )
            return None

        return await handler(event, data)
