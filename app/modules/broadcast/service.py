"""Shutdown announcement broadcast and automatic recovery service."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.constants import (
    shutdown_content_by_type,
    shutdown_recovery_content,
    shutdown_title_by_type,
)
from app.core.logging import get_logger
from app.database.models import ShutdownAnnouncement
from app.modules.broadcast.repository import BroadcastRepository
from app.modules.broadcast.schemas import (
    BroadcastDeliveryResult,
    BroadcastReport,
    ShutdownAnnouncementView,
)

logger = get_logger(__name__)

# Well below the Telegram Bot API limit (~30 messages/second). Kept small so
# tests remain fast while still enforcing safe pacing in production.
DEFAULT_SEND_INTERVAL_SECONDS = 0.05

# Session-level PostgreSQL advisory lock key that serializes recovery runs
# across the Public Bot and Admin Bot processes sharing one database.
_RECOVERY_ADVISORY_LOCK_KEY = 78017123

_ANNOUNCEMENT_TYPE_LABELS = {
    "maintenance": "Maintenance",
    "offline_mode": "Offline Mode",
    "recovery": "Pemulihan",
}


def announcement_type_label(announcement_type: str) -> str:
    return _ANNOUNCEMENT_TYPE_LABELS.get(announcement_type, announcement_type)


def _view_from_row(row: ShutdownAnnouncement) -> ShutdownAnnouncementView:
    return ShutdownAnnouncementView(
        announcement_id=row.id,
        announcement_type=row.announcement_type,
        title=row.title,
        content=row.content,
        status=row.status,
        total_targets=row.total_targets,
        successful=row.successful,
        failed=row.failed,
        started_at=row.started_at,
        completed_at=row.completed_at,
        recovery_status=row.recovery_status,
        recovery_total=row.recovery_total,
        recovery_successful=row.recovery_successful,
        recovery_failed=row.recovery_failed,
        recovery_started_at=row.recovery_started_at,
        recovery_completed_at=row.recovery_completed_at,
        admin_telegram_id=row.admin_telegram_id,
        created_at=row.created_at,
    )


class BroadcastService:
    def __init__(
        self,
        session_factory: async_sessionmaker[Any],
        *,
        send_interval_seconds: float = DEFAULT_SEND_INTERVAL_SECONDS,
    ) -> None:
        self._session_factory = session_factory
        self._send_interval = send_interval_seconds

    # ------------------------------------------------------------------ create

    async def create_announcement(
        self, admin_telegram_id: int, announcement_type: str
    ) -> ShutdownAnnouncementView:
        valid = {"maintenance", "offline_mode"}
        if announcement_type not in valid:
            raise ValueError("Jenis pengumuman tidak dikenal.")
        announcement = ShutdownAnnouncement(
            announcement_type=announcement_type,
            title=shutdown_title_by_type(announcement_type),
            content=shutdown_content_by_type(announcement_type),
            status="pending",
            admin_telegram_id=admin_telegram_id,
        )
        async with self._session_factory() as session:
            repo = BroadcastRepository(session)
            announcement = await repo.add_announcement(announcement)
            await session.commit()
        return _view_from_row(announcement)

    async def get_announcement(self, announcement_id: int) -> ShutdownAnnouncementView | None:
        async with self._session_factory() as session:
            repo = BroadcastRepository(session)
            row = await repo.get_announcement(announcement_id)
        if row is None:
            return None
        return _view_from_row(row)

    # ---------------------------------------------------------------- broadcast

    async def start_initial_broadcast(self, announcement_id: int, bot: Bot) -> BroadcastReport:
        """Run the initial shutdown broadcast after explicit admin confirmation."""
        async with self._session_factory() as session:
            repo = BroadcastRepository(session)
            row = await repo.get_announcement(announcement_id, for_update=True)
            if row is None:
                raise ValueError("Pengumuman tidak ditemukan.")
            if row.status != "pending":
                raise ValueError("Pengumuman sudah diproses atau tidak dalam status pending.")
            row.status = "in_progress"
            row.started_at = datetime.now(UTC)
            content = row.content
            announcement_type = row.announcement_type
            await session.commit()

        return await self._run_send_loop(
            session_factory=self._session_factory,
            bot=bot,
            announcement_id=announcement_id,
            content=content,
            announcement_type=announcement_type,
            delivery_type="initial",
        )

    @staticmethod
    async def _try_recovery_lock(session: AsyncSession) -> bool:
        result = await session.execute(
            text("SELECT pg_try_advisory_lock(:key)"),
            {"key": _RECOVERY_ADVISORY_LOCK_KEY},
        )
        return bool(result.scalar_one())

    @staticmethod
    async def _release_recovery_lock(session: AsyncSession) -> None:
        await session.execute(
            text("SELECT pg_advisory_unlock(:key)"),
            {"key": _RECOVERY_ADVISORY_LOCK_KEY},
        )
        await session.commit()

    async def start_recovery(self, announcement_id: int, bot: Bot) -> BroadcastReport | None:
        """Run recovery for one announcement. No-op if already completed."""
        async with self._session_factory() as lock_session:
            if not await self._try_recovery_lock(lock_session):
                return None
            try:
                async with self._session_factory() as session:
                    repo = BroadcastRepository(session)
                    row = await repo.get_announcement(announcement_id, for_update=True)
                    if row is None:
                        return None
                    if row.recovery_status == "completed":
                        return None
                    if row.status != "completed":
                        return None
                    row.recovery_status = "in_progress"
                    row.recovery_started_at = datetime.now(UTC)
                    announcement_type = row.announcement_type
                    await session.commit()

                return await self._run_send_loop(
                    session_factory=self._session_factory,
                    bot=bot,
                    announcement_id=announcement_id,
                    content=shutdown_recovery_content(),
                    announcement_type=announcement_type,
                    delivery_type="recovery",
                )
            finally:
                await self._release_recovery_lock(lock_session)

    async def recover_pending_startups(self, bot: Bot) -> list[BroadcastReport]:
        """Claim and run every announcement awaiting recovery.

        Safe to call on every startup. A session-level PostgreSQL advisory lock
        prevents the Public Bot and Admin Bot from running recovery at the same
        time, and ``FOR UPDATE SKIP LOCKED`` ensures only one process claims a
        given announcement. Interrupted recoveries (``in_progress``) are
        reclaimed and resumed without resending recipients already marked
        ``sent`` for the recovery delivery type.
        """
        reports: list[BroadcastReport] = []
        async with self._session_factory() as lock_session:
            if not await self._try_recovery_lock(lock_session):
                return reports
            try:
                while True:
                    async with self._session_factory() as session:
                        repo = BroadcastRepository(session)
                        row = await repo.claim_recovery()
                        if row is None:
                            await session.commit()
                            break
                        announcement_id = row.id
                        announcement_type = row.announcement_type
                        await session.commit()
                    report = await self._run_send_loop(
                        session_factory=self._session_factory,
                        bot=bot,
                        announcement_id=announcement_id,
                        content=shutdown_recovery_content(),
                        announcement_type=announcement_type,
                        delivery_type="recovery",
                    )
                    if report is not None:
                        reports.append(report)
            finally:
                await self._release_recovery_lock(lock_session)
        return reports

    # ---------------------------------------------------------------- send loop

    async def _run_send_loop(
        self,
        *,
        session_factory: async_sessionmaker[Any],
        bot: Bot,
        announcement_id: int,
        content: str,
        announcement_type: str,
        delivery_type: str,
    ) -> BroadcastReport:
        bot_id = getattr(bot, "id", None)

        async with session_factory() as session:
            repo = BroadcastRepository(session)
            # Total targets = every registered user (telegram_id is the target).
            all_recipients = await repo.all_recipient_telegram_ids()
            total_targets = len(all_recipients)

            # Skip recipients already successfully delivered for this type so a
            # resumed/interrupted broadcast never sends duplicates.
            already_sent = await repo.get_sent_telegram_ids(announcement_id, delivery_type)
            recipients = [
                telegram_id
                for telegram_id in all_recipients
                if telegram_id not in already_sent and telegram_id != bot_id
            ]

            successful_this_run = 0
            failed_this_run = 0

            for index, telegram_id in enumerate(recipients):
                error_reason: str | None = None
                try:
                    await bot.send_message(chat_id=telegram_id, text=content)
                    sent_at = datetime.now(UTC)
                    await repo.upsert_delivery(
                        announcement_id=announcement_id,
                        telegram_id=telegram_id,
                        delivery_type=delivery_type,
                        status="sent",
                        error_reason=None,
                        sent_at=sent_at,
                    )
                    successful_this_run += 1
                except TelegramAPIError as exc:  # noqa: BLE001 - isolate per recipient
                    error_reason = type(exc).__name__
                    logger.warning(
                        "broadcast_send_failed",
                        extra={
                            "announcement_id": announcement_id,
                            "telegram_id": telegram_id,
                            "error_type": type(exc).__name__,
                        },
                    )
                    await repo.upsert_delivery(
                        announcement_id=announcement_id,
                        telegram_id=telegram_id,
                        delivery_type=delivery_type,
                        status="failed",
                        error_reason=error_reason,
                        sent_at=None,
                    )
                    failed_this_run += 1
                except Exception:  # noqa: BLE001 - never stop broadcast on unexpected error
                    logger.exception(
                        "broadcast_send_unexpected_failed",
                        extra={
                            "announcement_id": announcement_id,
                            "telegram_id": telegram_id,
                        },
                    )
                    error_reason = "UnexpectedError"
                    await repo.upsert_delivery(
                        announcement_id=announcement_id,
                        telegram_id=telegram_id,
                        delivery_type=delivery_type,
                        status="failed",
                        error_reason=error_reason,
                        sent_at=None,
                    )
                    failed_this_run += 1
                await session.commit()

                # Pace sends between recipients (not after the last one).
                if index + 1 < len(recipients) and self._send_interval > 0:
                    await asyncio.sleep(self._send_interval)

            now = datetime.now(UTC)
            announcement_row = await repo.get_announcement(announcement_id, for_update=True)
            if announcement_row is None:
                raise ValueError("Pengumuman hilang saat broadcast.")
            if delivery_type == "initial":
                announcement_row.total_targets = total_targets
                announcement_row.successful = successful_this_run
                announcement_row.failed = failed_this_run
                announcement_row.completed_at = now
                announcement_row.status = "completed"
                announcement_row.recovery_status = "pending"
                report_successful = successful_this_run
                report_failed = failed_this_run
                report_recovery_total = 0
                report_recovery_successful = 0
                report_recovery_failed = 0
                report_recovery_status = "pending"
            else:
                cumulative_successful = await repo.count_deliveries(
                    announcement_id, "recovery", "sent"
                )
                cumulative_failed = await repo.count_deliveries(
                    announcement_id, "recovery", "failed"
                )
                announcement_row.recovery_status = "completed"
                announcement_row.recovery_completed_at = now
                announcement_row.recovery_total = total_targets
                announcement_row.recovery_successful = cumulative_successful
                announcement_row.recovery_failed = cumulative_failed
                report_successful = cumulative_successful
                report_failed = cumulative_failed
                report_recovery_total = total_targets
                report_recovery_successful = cumulative_successful
                report_recovery_failed = cumulative_failed
                report_recovery_status = "completed"

            failure_rows = await repo.list_failures(announcement_id, delivery_type, limit=1000)
            report_failures = [
                BroadcastDeliveryResult(
                    announcement_id=row.announcement_id,
                    telegram_id=row.telegram_id,
                    delivery_type=row.delivery_type,
                    status=row.status,
                    error_reason=row.error_reason,
                    sent_at=row.sent_at,
                )
                for row in failure_rows
            ]
            await session.commit()

        return BroadcastReport(
            announcement_id=announcement_id,
            announcement_type=announcement_type,
            total_targets=total_targets,
            successful=report_successful,
            failed=report_failed,
            recovery_status=report_recovery_status,
            recovery_total=report_recovery_total,
            recovery_successful=report_recovery_successful,
            recovery_failed=report_recovery_failed,
            failures=report_failures,
        )
