"""Unit tests for the shutdown announcement broadcast and recovery service."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import pytest
from aiogram.exceptions import TelegramAPIError

from app.core.config import Settings
from app.core.database import Database
from app.modules.broadcast.service import BroadcastService
from tests.conftest import ADMIN_TELEGRAM_ID


class FakeBot:
    def __init__(self, *, fail_ids: set[int] | None = None, fail_all: bool = False) -> None:
        self.sent: list[tuple[int, str]] = []
        self.fail_ids = set(fail_ids or set())
        self.fail_all = fail_all
        self.id = 123456789

    async def send_message(self, chat_id: int, text: str, **kwargs: Any) -> bool:
        if self.fail_all or int(chat_id) in self.fail_ids:
            raise TelegramAPIError(method=None, message="blocked by user")
        self.sent.append((int(chat_id), text))
        return True


@pytest.fixture
def service(database: Database, settings: Settings) -> BroadcastService:
    return BroadcastService(database.session_factory, send_interval_seconds=0)


async def _make_users(auth_service, telegram_ids: list[int]) -> None:
    for telegram_id in telegram_ids:
        await auth_service.get_or_create_user(telegram_id)


async def test_initial_broadcast_sends_to_all_registered_users(
    service: BroadcastService, auth_service, database: Database
) -> None:
    ids = [1001, 1002, 1003]
    await _make_users(auth_service, ids)

    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    bot = FakeBot()
    report = await service.start_initial_broadcast(announcement.announcement_id, bot)

    assert report.total_targets == 3
    assert report.successful == 3
    assert report.failed == 0
    assert report.recovery_status == "pending"
    assert {chat_id for chat_id, _ in bot.sent} == set(ids)

    row = await service.get_announcement(announcement.announcement_id)
    assert row is not None
    assert row.status == "completed"
    assert row.recovery_status == "pending"
    assert row.total_targets == 3
    assert row.successful == 3


async def test_broadcast_records_failure_per_recipient_and_continues(
    service: BroadcastService, auth_service, database: Database
) -> None:
    ids = [2001, 2002, 2003]
    await _make_users(auth_service, ids)

    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "offline_mode")
    bot = FakeBot(fail_ids={2002})
    report = await service.start_initial_broadcast(announcement.announcement_id, bot)

    assert report.total_targets == 3
    assert report.successful == 2
    assert report.failed == 1
    assert {chat_id for chat_id, _ in bot.sent} == {2001, 2003}
    assert len(report.failures) == 1
    assert report.failures[0].telegram_id == 2002
    assert report.failures[0].error_reason is not None
    assert report.failures[0].delivery_type == "initial"

    row = await service.get_announcement(announcement.announcement_id)
    assert row.status == "completed"
    assert row.recovery_status == "pending"


async def test_broadcast_does_not_send_to_itself(
    service: BroadcastService, auth_service, database: Database
) -> None:
    ids = [3001, 3002]
    await _make_users(auth_service, ids)

    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    bot = FakeBot()
    bot.id = 3001  # bot id matches one recipient
    report = await service.start_initial_broadcast(announcement.announcement_id, bot)

    assert report.total_targets == 2
    assert report.successful == 1
    assert report.failed == 0
    assert {chat_id for chat_id, _ in bot.sent} == {3002}


async def test_recovery_runs_once_per_completed_shutdown(
    service: BroadcastService, auth_service, database: Database
) -> None:
    ids = [4001, 4002]
    await _make_users(auth_service, ids)

    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    bot1 = FakeBot()
    await service.start_initial_broadcast(announcement.announcement_id, bot1)

    bot2 = FakeBot()
    reports = await service.recover_pending_startups(bot2)
    assert len(reports) == 1
    assert reports[0].recovery_status == "completed"
    assert {chat_id for chat_id, _ in bot2.sent} == set(ids)

    row = await service.get_announcement(announcement.announcement_id)
    assert row.recovery_status == "completed"

    # Second startup: recovery already completed, no duplicate broadcast.
    bot3 = FakeBot()
    reports = await service.recover_pending_startups(bot3)
    assert reports == []
    assert bot3.sent == []


async def test_recovery_resumes_without_duplicating_sent_recipients(
    service: BroadcastService, auth_service, database: Database
) -> None:
    ids = [5001, 5002, 5003]
    await _make_users(auth_service, ids)

    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    bot1 = FakeBot()
    await service.start_initial_broadcast(announcement.announcement_id, bot1)

    # Simulate an interrupted recovery: mark recovery in progress and one
    # recipient already successfully recovered.
    async with service._session_factory() as session:
        from app.database.models import BroadcastDeliveryStatus
        from app.modules.broadcast.repository import BroadcastRepository

        repo = BroadcastRepository(session)
        row = await repo.get_announcement(announcement.announcement_id, for_update=True)
        row.status = "completed"
        row.recovery_status = "in_progress"
        row.recovery_started_at = datetime.now(UTC)
        session.add(
            BroadcastDeliveryStatus(
                announcement_id=announcement.announcement_id,
                telegram_id=5001,
                delivery_type="recovery",
                status="sent",
            )
        )
        await session.commit()

    bot2 = FakeBot()
    reports = await service.recover_pending_startups(bot2)
    assert len(reports) == 1
    # 5001 already recovered; only 5002 and 5003 receive recovery.
    assert {chat_id for chat_id, _ in bot2.sent} == {5002, 5003}

    row = await service.get_announcement(announcement.announcement_id)
    assert row.recovery_status == "completed"


async def test_crashed_broadcast_is_not_marked_completed_and_no_recovery(
    service: BroadcastService, auth_service, database: Database
) -> None:
    ids = [6001, 6002]
    await _make_users(auth_service, ids)

    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    # Simulate a crash before completion: mark in progress without running sends.
    async with service._session_factory() as session:
        from app.modules.broadcast.repository import BroadcastRepository

        repo = BroadcastRepository(session)
        row = await repo.get_announcement(announcement.announcement_id, for_update=True)
        row.status = "in_progress"
        row.started_at = datetime.now(UTC)
        await session.commit()

    bot = FakeBot()
    reports = await service.recover_pending_startups(bot)
    assert reports == []
    assert bot.sent == []

    row = await service.get_announcement(announcement.announcement_id)
    assert row.status == "in_progress"
    assert row.recovery_status == "none"


async def test_rate_limit_interval_is_applied(
    service: BroadcastService, auth_service, database: Database
) -> None:
    await _make_users(auth_service, [7001, 7002])
    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")

    paced = BroadcastService(service._session_factory, send_interval_seconds=0.05)
    bot = FakeBot()
    with patch("app.modules.broadcast.service.asyncio.sleep") as mock_sleep:
        await paced.start_initial_broadcast(announcement.announcement_id, bot)
    # One sleep between the two sends.
    assert mock_sleep.call_count >= 1
    mock_sleep.assert_any_call(0.05)


class SlowBot(FakeBot):
    def __init__(self, delay: float = 0.02) -> None:
        super().__init__()
        self.delay = delay

    async def send_message(self, chat_id: int, text: str, **kwargs: Any) -> bool:
        import asyncio

        await asyncio.sleep(self.delay)
        return await super().send_message(chat_id, text, **kwargs)


class UnexpectedErrorBot(FakeBot):
    def __init__(self, unexpected_ids: set[int]) -> None:
        super().__init__()
        self.unexpected_ids = set(unexpected_ids)

    async def send_message(self, chat_id: int, text: str, **kwargs: Any) -> bool:
        if int(chat_id) in self.unexpected_ids:
            raise RuntimeError("unexpected crash")
        return await super().send_message(chat_id, text, **kwargs)


class SimulatedCrash(BaseException):
    pass


class CrashingBot(FakeBot):
    def __init__(self, crash_on: int) -> None:
        super().__init__()
        self.crash_on = crash_on

    async def send_message(self, chat_id: int, text: str, **kwargs: Any) -> bool:
        if int(chat_id) == self.crash_on:
            raise SimulatedCrash("process crashed")
        return await super().send_message(chat_id, text, **kwargs)


async def test_broadcast_records_delivery_status_for_every_recipient(
    service: BroadcastService, auth_service, database: Database
) -> None:
    from sqlalchemy import select

    from app.database.models import BroadcastDeliveryStatus

    ids = [2101, 2102, 2103]
    await _make_users(auth_service, ids)
    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    await service.start_initial_broadcast(announcement.announcement_id, FakeBot(fail_ids={2102}))

    async with database.session_factory() as session:
        rows = (await session.execute(select(BroadcastDeliveryStatus))).scalars().all()
    by_id = {row.telegram_id: row for row in rows}
    assert set(by_id) == set(ids)
    assert len(rows) == 3
    assert by_id[2101].status == "sent" and by_id[2101].sent_at is not None
    assert by_id[2103].status == "sent" and by_id[2103].sent_at is not None
    assert by_id[2102].status == "failed"
    assert by_id[2102].error_reason == "TelegramAPIError"
    assert by_id[2102].sent_at is None
    assert all(row.delivery_type == "initial" for row in rows)


async def test_broadcast_continues_after_unexpected_error_and_reports_actual(
    service: BroadcastService, auth_service, database: Database
) -> None:
    ids = [2201, 2202, 2203]
    await _make_users(auth_service, ids)
    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "offline_mode")
    report = await service.start_initial_broadcast(
        announcement.announcement_id, UnexpectedErrorBot({2202})
    )

    assert report.total_targets == 3
    assert report.successful == 2
    assert report.failed == 1
    assert [failure.telegram_id for failure in report.failures] == [2202]
    assert report.failures[0].error_reason == "UnexpectedError"

    row = await service.get_announcement(announcement.announcement_id)
    assert row is not None
    assert row.successful == 2 and row.failed == 1


async def test_recipient_selection_includes_all_registration_states_without_duplicates(
    service: BroadcastService,
    auth_service,
    make_user,
    database: Database,
) -> None:
    # Just pressed /start: user row exists but nothing else.
    await auth_service.get_or_create_user(8001)
    # No consent, no profile.
    await auth_service.get_or_create_user(8002)
    # Pending Campus Outfit review, no profile.
    await make_user(
        8003,
        verify=False,
        pending_verification=True,
        create_profile=False,
    )
    # Approved but no profile yet.
    await make_user(8004, verify=True, create_profile=False)
    # Fully verified user with profile.
    await make_user(8005)

    expected = {8001, 8002, 8003, 8004, 8005}
    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    bot = FakeBot()
    report = await service.start_initial_broadcast(announcement.announcement_id, bot)

    recipients = [chat_id for chat_id, _ in bot.sent]
    assert sorted(recipients) == sorted(expected)
    assert len(recipients) == len(set(recipients))
    assert report.total_targets == len(expected)
    assert report.successful == len(expected)
    assert report.failed == 0


async def test_recipient_source_is_users_telegram_id_only(
    service: BroadcastService, auth_service, database: Database
) -> None:
    from sqlalchemy import func, select

    from app.database.models import BroadcastDeliveryStatus, User

    ids = [8101, 8102]
    await _make_users(auth_service, ids)
    async with database.session_factory() as session:
        users = (await session.execute(select(User.telegram_id))).scalars().all()
    assert sorted(users) == sorted(ids)

    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    bot = FakeBot()
    await service.start_initial_broadcast(announcement.announcement_id, bot)
    assert sorted(chat_id for chat_id, _ in bot.sent) == sorted(ids)

    async with database.session_factory() as session:
        distinct_targets = (
            await session.execute(
                select(func.count(func.distinct(BroadcastDeliveryStatus.telegram_id)))
            )
        ).scalar_one()
        total_rows = (
            await session.execute(select(func.count(BroadcastDeliveryStatus.id)))
        ).scalar_one()
    assert distinct_targets == total_rows == len(ids)


async def test_recovery_with_no_pending_does_not_send(
    service: BroadcastService, database: Database
) -> None:
    bot = FakeBot()
    reports = await service.recover_pending_startups(bot)
    assert reports == []
    assert bot.sent == []


async def test_recovery_uses_recovery_template_and_preserves_initial_report(
    service: BroadcastService, auth_service, database: Database
) -> None:
    from app.core.constants import shutdown_recovery_content

    ids = [4101, 4102, 4103]
    await _make_users(auth_service, ids)
    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    initial_bot = FakeBot(fail_ids={4102})
    initial_report = await service.start_initial_broadcast(
        announcement.announcement_id, initial_bot
    )
    initial_row = await service.get_announcement(announcement.announcement_id)
    assert initial_row is not None
    initial_completed_at = initial_row.completed_at
    assert initial_report.successful == 2 and initial_report.failed == 1

    recovery_bot = FakeBot()
    reports = await service.recover_pending_startups(recovery_bot)
    assert len(reports) == 1
    assert {chat_id for chat_id, _ in recovery_bot.sent} == set(ids)
    for _, text in recovery_bot.sent:
        assert text == shutdown_recovery_content()
        assert "pemeliharaan" not in text.lower()

    row = await service.get_announcement(announcement.announcement_id)
    assert row is not None
    assert row.status == "completed"
    assert row.total_targets == 3
    assert row.successful == 2
    assert row.failed == 1
    assert row.completed_at == initial_completed_at
    assert row.recovery_status == "completed"
    assert row.recovery_total == 3
    assert row.recovery_successful == 3
    assert row.recovery_failed == 0
    assert row.recovery_completed_at is not None
    assert reports[0].successful == 3
    assert reports[0].failed == 0
    assert reports[0].recovery_successful == 3


async def test_recovery_resumes_after_crash_without_duplicates(
    service: BroadcastService, auth_service, database: Database
) -> None:
    ids = [9101, 9102, 9103]
    await _make_users(auth_service, ids)
    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    await service.start_initial_broadcast(announcement.announcement_id, FakeBot())

    crash_bot = CrashingBot(crash_on=9102)
    with pytest.raises(SimulatedCrash):
        await service.recover_pending_startups(crash_bot)
    assert {chat_id for chat_id, _ in crash_bot.sent} == {9101}

    interrupted = await service.get_announcement(announcement.announcement_id)
    assert interrupted is not None
    assert interrupted.recovery_status == "in_progress"
    assert interrupted.recovery_completed_at is None

    resume_bot = FakeBot()
    reports = await service.recover_pending_startups(resume_bot)
    assert len(reports) == 1
    assert {chat_id for chat_id, _ in resume_bot.sent} == {9102, 9103}
    assert reports[0].recovery_successful == 3

    row = await service.get_announcement(announcement.announcement_id)
    assert row is not None
    assert row.recovery_status == "completed"
    assert row.recovery_total == 3
    assert row.recovery_successful == 3
    assert row.recovery_failed == 0

    third_bot = FakeBot()
    assert await service.recover_pending_startups(third_bot) == []
    assert third_bot.sent == []


async def test_crash_during_initial_broadcast_not_treated_as_success_or_recovery(
    service: BroadcastService, auth_service, database: Database
) -> None:
    ids = [9201, 9202, 9203]
    await _make_users(auth_service, ids)
    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")

    crash_bot = CrashingBot(crash_on=9202)
    with pytest.raises(SimulatedCrash):
        await service.start_initial_broadcast(announcement.announcement_id, crash_bot)
    assert {chat_id for chat_id, _ in crash_bot.sent} == {9201}

    row = await service.get_announcement(announcement.announcement_id)
    assert row is not None
    assert row.status == "in_progress"
    assert row.recovery_status == "none"
    assert row.completed_at is None

    recovery_bot = FakeBot()
    assert await service.recover_pending_startups(recovery_bot) == []
    assert recovery_bot.sent == []


async def test_failed_shutdown_announcement_does_not_trigger_recovery(
    service: BroadcastService, auth_service, database: Database
) -> None:
    from app.modules.broadcast.repository import BroadcastRepository

    await _make_users(auth_service, [9301])
    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    async with service._session_factory() as session:
        repo = BroadcastRepository(session)
        row = await repo.get_announcement(announcement.announcement_id, for_update=True)
        assert row is not None
        row.status = "failed"
        row.recovery_status = "none"
        await session.commit()

    bot = FakeBot()
    assert await service.recover_pending_startups(bot) == []
    assert bot.sent == []


async def test_concurrent_startup_recovery_runs_only_once(
    service: BroadcastService, auth_service, database: Database
) -> None:
    import asyncio

    ids = [9401, 9402, 9403]
    await _make_users(auth_service, ids)
    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    await service.start_initial_broadcast(announcement.announcement_id, FakeBot())

    other = BroadcastService(database.session_factory, send_interval_seconds=0)
    bot_a = SlowBot(delay=0.02)
    bot_b = SlowBot(delay=0.02)
    results = await asyncio.gather(
        service.recover_pending_startups(bot_a),
        other.recover_pending_startups(bot_b),
    )
    report_lists = [result for result in results if result]
    assert len(report_lists) == 1
    assert len(report_lists[0]) == 1
    sent = [chat_id for chat_id, _ in bot_a.sent + bot_b.sent]
    assert sorted(sent) == sorted(ids)
    assert len(sent) == len(set(sent))

    row = await service.get_announcement(announcement.announcement_id)
    assert row is not None
    assert row.recovery_status == "completed"


async def test_duplicate_initial_broadcast_is_rejected(
    service: BroadcastService, auth_service, database: Database
) -> None:
    await _make_users(auth_service, [9501])
    announcement = await service.create_announcement(ADMIN_TELEGRAM_ID, "maintenance")
    bot = FakeBot()
    await service.start_initial_broadcast(announcement.announcement_id, bot)
    assert len(bot.sent) == 1

    second_bot = FakeBot()
    with pytest.raises(ValueError, match="sudah diproses"):
        await service.start_initial_broadcast(announcement.announcement_id, second_bot)
    assert second_bot.sent == []
