"""Integration tests for GeneralAnnouncementService and repositories."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.methods import SendMessage
from sqlalchemy import select

from app.core.config import Settings
from app.core.database import Database
from app.core.exceptions import AdminRequired, ValidationError
from app.database.models import (
    GeneralAnnouncement,
    GeneralAnnouncementDelivery,
    ShutdownAnnouncement,
)
from app.modules.announcements.service import GeneralAnnouncementService
from app.modules.authentication.service import AuthenticationService
from tests.conftest import ADMIN_TELEGRAM_ID

pytestmark = pytest.mark.asyncio


def _fake_bot(*, bot_id: int = 777000, side_effect=None) -> AsyncMock:
    bot = AsyncMock()
    bot.id = bot_id
    bot.send_message = AsyncMock(side_effect=side_effect)
    return bot


async def test_general_announcement_requires_admin(
    database: Database,
    settings: Settings,
) -> None:
    service = GeneralAnnouncementService(
        database.session_factory, settings, send_interval_seconds=0
    )
    non_admin = ADMIN_TELEGRAM_ID + 1

    with pytest.raises(AdminRequired):
        await service.count_recipients(non_admin)
    with pytest.raises(AdminRequired):
        await service.count_announcements(non_admin)
    with pytest.raises(AdminRequired):
        await service.list_announcements(non_admin)
    with pytest.raises(AdminRequired):
        await service.get_announcement(non_admin, 1)
    with pytest.raises(AdminRequired):
        await service.list_failures(non_admin, 1)
    with pytest.raises(AdminRequired):
        await service.create_announcement(non_admin, "Halo")


async def test_create_announcement_is_idempotent_by_request_token(
    database: Database,
    settings: Settings,
) -> None:
    service = GeneralAnnouncementService(
        database.session_factory, settings, send_interval_seconds=0
    )
    first = await service.create_announcement(
        ADMIN_TELEGRAM_ID,
        "Pengumuman satu",
        request_token="tok-abc-123",
    )
    second = await service.create_announcement(
        ADMIN_TELEGRAM_ID,
        "Pengumuman satu",
        request_token="tok-abc-123",
    )
    assert first.announcement_id == second.announcement_id
    assert await service.count_announcements(ADMIN_TELEGRAM_ID) == 1


async def test_broadcast_sends_plain_text_to_all_users_and_excludes_bot(
    database: Database,
    settings: Settings,
    auth_service: AuthenticationService,
) -> None:
    await auth_service.get_or_create_user(1001)
    await auth_service.get_or_create_user(1002)
    await auth_service.get_or_create_user(777000)  # bot's own ID must be excluded

    service = GeneralAnnouncementService(
        database.session_factory, settings, send_interval_seconds=0
    )
    created = await service.create_announcement(
        ADMIN_TELEGRAM_ID,
        "Halo <b>semua</b>\nBaris 2",
        request_token="tok-send-all",
    )
    bot = _fake_bot(bot_id=777000)
    report = await service.start_broadcast(
        created.announcement_id, bot, admin_telegram_id=ADMIN_TELEGRAM_ID
    )

    assert report.status == "completed"
    assert report.total_targets == 2
    assert report.successful == 2
    assert report.failed == 0

    sent_chat_ids = [call.kwargs["chat_id"] for call in bot.send_message.call_args_list]
    assert sent_chat_ids == [1001, 1002]
    assert all(call.kwargs["parse_mode"] is None for call in bot.send_message.call_args_list)

    # Duplicate broadcast must be rejected.
    with pytest.raises(ValidationError):
        await service.start_broadcast(
            created.announcement_id, bot, admin_telegram_id=ADMIN_TELEGRAM_ID
        )


async def test_broadcast_isolates_recipient_errors_and_retries_rate_limit(
    database: Database,
    settings: Settings,
    auth_service: AuthenticationService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await auth_service.get_or_create_user(2001)
    await auth_service.get_or_create_user(2002)
    await auth_service.get_or_create_user(2003)

    monkeypatch.setattr("app.modules.announcements.service.asyncio.sleep", AsyncMock())

    attempts: dict[int, int] = {}

    async def fake_send_message(*, chat_id: int, text: str, parse_mode=None):
        attempts[chat_id] = attempts.get(chat_id, 0) + 1
        if chat_id == 2001:
            raise TelegramForbiddenError(
                method=SendMessage(chat_id=chat_id, text=text),
                message="bot was blocked by the user",
            )
        if chat_id == 2002 and attempts[chat_id] == 1:
            raise TelegramRetryAfter(
                method=SendMessage(chat_id=chat_id, text=text),
                message="Too Many Requests",
                retry_after=1,
            )
        return None

    service = GeneralAnnouncementService(
        database.session_factory, settings, send_interval_seconds=0
    )
    created = await service.create_announcement(
        ADMIN_TELEGRAM_ID, "Pengumuman uji", request_token="tok-errors"
    )
    bot = _fake_bot(side_effect=fake_send_message)
    report = await service.start_broadcast(
        created.announcement_id, bot, admin_telegram_id=ADMIN_TELEGRAM_ID
    )

    assert report.status == "completed"
    assert report.total_targets == 3
    assert report.successful == 2
    assert report.failed == 1
    assert attempts[2002] == 2
    assert [(f.telegram_id, f.error_reason) for f in report.failures] == [
        (2001, "TelegramForbiddenError")
    ]


async def test_recover_interrupted_resumes_only_pending_and_ignores_shutdown(
    database: Database,
    settings: Settings,
    auth_service: AuthenticationService,
) -> None:
    await auth_service.get_or_create_user(3001)
    await auth_service.get_or_create_user(3002)

    async with database.session_factory() as session:
        shutdown = ShutdownAnnouncement(
            announcement_type="maintenance",
            title="Shutdown",
            content="Maintenance",
            status="completed",
            recovery_status="pending",
            admin_telegram_id=ADMIN_TELEGRAM_ID,
        )
        announcement = GeneralAnnouncement(
            content="Lanjutkan",
            request_token="tok-resume",
            status="in_progress",
            total_targets=2,
            successful=1,
            failed=0,
            admin_telegram_id=ADMIN_TELEGRAM_ID,
        )
        session.add_all([shutdown, announcement])
        await session.flush()
        session.add_all(
            [
                GeneralAnnouncementDelivery(
                    announcement_id=announcement.id,
                    telegram_id=3001,
                    status="sent",
                ),
                GeneralAnnouncementDelivery(
                    announcement_id=announcement.id,
                    telegram_id=3002,
                    status="pending",
                ),
            ]
        )
        await session.commit()
        shutdown_id = shutdown.id

    service = GeneralAnnouncementService(
        database.session_factory, settings, send_interval_seconds=0
    )
    bot = _fake_bot()
    reports = await service.recover_interrupted(bot)

    assert len(reports) == 1
    assert reports[0].status == "completed"
    assert reports[0].successful == 2
    assert reports[0].failed == 0
    assert [call.kwargs["chat_id"] for call in bot.send_message.call_args_list] == [3002]

    # Shutdown announcement must remain completely untouched.
    async with database.session_factory() as session:
        refreshed = (
            await session.execute(
                select(ShutdownAnnouncement).where(ShutdownAnnouncement.id == shutdown_id)
            )
        ).scalar_one()
        assert refreshed.recovery_status == "pending"
