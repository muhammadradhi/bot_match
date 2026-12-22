"""Loads the Telegram user and blocks suspended or banned accounts."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.core.constants import AccountStatus, is_post_delete_later_text
from app.core.logging import get_logger
from app.modules.authentication.service import (
    AuthenticationService,
    normalize_telegram_username,
)

logger = get_logger(__name__)


class UserContextMiddleware(BaseMiddleware):
    def __init__(self, auth_service: AuthenticationService) -> None:
        self._auth_service = auth_service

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

        if (
            isinstance(event, Message)
            and is_post_delete_later_text(event.text)
            and await self._auth_service.get_user_by_telegram_id(telegram_user.id)
            is None
        ):
            return await handler(event, data)

        user = await self._auth_service.get_or_create_user(telegram_user.id)
        normalized_username = normalize_telegram_username(
            getattr(telegram_user, "username", None)
        )
        if user.telegram_username != normalized_username:
            updated = await self._auth_service.update_telegram_username(
                telegram_user.id, telegram_user.username
            )
            if updated is not None:
                user = updated
        if user.account_status != AccountStatus.ACTIVE.value:
            if isinstance(event, CallbackQuery):
                await event.answer("Akun kamu sedang tidak aktif.", show_alert=True)
            elif isinstance(event, Message):
                await event.answer("Akun kamu sedang ditangguhkan atau dibanned.")
            logger.info(
                "inactive_user_blocked",
                extra={"user_id": user.id, "account_status": user.account_status},
            )
            return None

        data["user"] = user
        return await handler(event, data)
