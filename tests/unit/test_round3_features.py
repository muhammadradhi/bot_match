from __future__ import annotations

from datetime import UTC, datetime

import pytest
from aiogram.types import Chat, Message, ReplyKeyboardMarkup
from aiogram.types import User as TgUser

from app.bot.keyboards.reply import post_delete_keyboard
from app.bot.middlewares.user import UserContextMiddleware
from app.bot.utils.admin_notifications import (
    new_verification_admin_keyboard,
    notify_admins_new_verification,
)
from app.core.constants import POST_DELETE_CREATE_LABEL, POST_DELETE_LATER_LABEL


class CaptureBot:
    def __init__(self, failing: set[int] | None = None) -> None:
        self.failing = failing or set()
        self.sent: list[tuple[int, str, object]] = []

    async def send_message(
        self, chat_id: int, text: str, reply_markup: object = None
    ) -> None:
        if chat_id in self.failing:
            raise RuntimeError("delivery failed")
        self.sent.append((chat_id, text, reply_markup))


def _message(chat_id: int, text: str) -> Message:
    return Message(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=chat_id, type="private"),
        from_user=TgUser(id=chat_id, is_bot=False, first_name="Test"),
        text=text,
    )


def test_post_delete_keyboard_has_both_recovery_choices() -> None:
    keyboard = post_delete_keyboard()
    assert isinstance(keyboard, ReplyKeyboardMarkup)
    assert [[button.text for button in row] for row in keyboard.keyboard] == [
        [POST_DELETE_CREATE_LABEL, POST_DELETE_LATER_LABEL]
    ]


async def test_admin_notification_notifies_admins_and_handles_partial_failure() -> None:
    bot = CaptureBot(failing={222})
    delivered = await notify_admins_new_verification(
        bot,
        [111, 222, 333],
        verification_id=42,
        telegram_id=777,
        submitted_at=datetime(2026, 1, 2, 3, 4, tzinfo=UTC),
    )
    assert delivered == 2
    assert [chat_id for chat_id, _, _ in bot.sent] == [111, 333]
    text = bot.sent[0][1]
    assert "#42" in text
    assert "777" in text
    assert "2026-01-02 03:04 UTC" in text
    keyboard = bot.sent[0][2]
    assert isinstance(keyboard, ReplyKeyboardMarkup)
    labels = [button.text for row in keyboard.keyboard for button in row]
    assert labels == ["Tinjau Pengajuan #42", "Verifikasi"]


async def test_admin_notification_requires_bot_id_and_admins() -> None:
    bot = CaptureBot()
    assert (
        await notify_admins_new_verification(
            None,
            [111],
            verification_id=42,
            telegram_id=777,
            submitted_at=None,
        )
        == 0
    )
    assert (
        await notify_admins_new_verification(
            bot,
            [],
            verification_id=42,
            telegram_id=777,
            submitted_at=None,
        )
        == 0
    )
    assert (
        await notify_admins_new_verification(
            bot,
            [111],
            verification_id=None,
            telegram_id=777,
            submitted_at=None,
        )
        == 0
    )
    assert bot.sent == []


def test_new_verification_keyboard_links_to_review_and_queue() -> None:
    keyboard = new_verification_admin_keyboard(99)
    assert isinstance(keyboard, ReplyKeyboardMarkup)
    assert [
        button.text for row in keyboard.keyboard for button in row
    ] == ["Tinjau Pengajuan #99", "Verifikasi"]


async def test_post_delete_later_does_not_create_user_when_absent() -> None:
    class FakeAuthService:
        def __init__(self) -> None:
            self.created = False

        async def get_user_by_telegram_id(self, telegram_id: int):
            return None

        async def get_or_create_user(self, telegram_id: int):
            self.created = True
            return object()

    auth = FakeAuthService()
    middleware = UserContextMiddleware(auth)  # type: ignore[arg-type]
    called = False

    async def handler(event, data) -> None:
        nonlocal called
        called = True

    message = _message(321, POST_DELETE_LATER_LABEL)
    await middleware(
        handler,
        message,
        {"event_from_user": message.from_user},
    )
    assert called is True
    assert auth.created is False


async def test_post_delete_later_ignores_surrounding_whitespace() -> None:
    class FakeAuthService:
        def __init__(self) -> None:
            self.created = False

        async def get_user_by_telegram_id(self, telegram_id: int):
            return None

        async def get_or_create_user(self, telegram_id: int):
            self.created = True
            return object()

    auth = FakeAuthService()
    middleware = UserContextMiddleware(auth)  # type: ignore[arg-type]
    called = False

    async def handler(event, data) -> None:
        nonlocal called
        called = True

    message = _message(323, f"  {POST_DELETE_LATER_LABEL}  ")
    await middleware(
        handler,
        message,
        {"event_from_user": message.from_user},
    )
    assert called is True
    assert auth.created is False


async def test_other_text_still_creates_user() -> None:
    class FakeAuthService:
        def __init__(self) -> None:
            self.created = False

        async def get_or_create_user(self, telegram_id: int):
            self.created = True
            raise RuntimeError("created")

    auth = FakeAuthService()
    middleware = UserContextMiddleware(auth)  # type: ignore[arg-type]

    async def handler(event, data) -> None:
        return None

    message = _message(322, "/start")
    with pytest.raises(RuntimeError, match="created"):
        await middleware(
            handler,
            message,
            {"event_from_user": message.from_user},
        )
    assert auth.created is True
