"""General (text-only) announcement broadcast service.

General announcements are completely independent from shutdown announcements:
they use their own tables (``general_announcements`` and
``general_announcement_deliveries``), their own lifecycle, and are never
touched by shutdown startup recovery. Delivery is always performed by the
Public Bot passed in by the Admin Bot caller.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import GENERAL_ANNOUNCEMENT_MAX_LENGTH
from app.core.exceptions import AdminRequired, ValidationError
from app.core.logging import get_logger
from app.database.models import GeneralAnnouncement
from app.modules.announcements.repository import GeneralAnnouncementRepository
from app.modules.announcements.schemas import (
    GeneralAnnouncementFailure,
    GeneralAnnouncementReport,
    GeneralAnnouncementView,
)

logger = get_logger(__name__)

DEFAULT_SEND_INTERVAL_SECONDS = 0.05
_ANNOUNCEMENT_LOCK_NAMESPACE = 78017124
_MAX_RETRY_AFTER_ATTEMPTS = 3


def telegram_text_units(value: str) -> int:
    """Return Telegram's UTF-16 code-unit length for a text payload."""
    return len(value.encode("utf-16-le")) // 2


def validate_announcement_content(content: str) -> str:
    if not isinstance(content, str):
        raise ValidationError("Isi pengumuman harus berupa teks.")
    if not content.strip():
        raise ValidationError("Isi pengumuman tidak boleh kosong.")
    units = telegram_text_units(content)
    if units > GENERAL_ANNOUNCEMENT_MAX_LENGTH:
        raise ValidationError(
            f"Isi pengumuman terlalu panjang ({units} karakter). "
            f"Maksimal {GENERAL_ANNOUNCEMENT_MAX_LENGTH} karakter."
        )
    return content


def _view_from_row(row: GeneralAnnouncement) -> GeneralAnnouncementView:
    return GeneralAnnouncementView(
        announcement_id=row.id,
        content=row.content,
        status=row.status,
        total_targets=row.total_targets,
        successful=row.successful,
        failed=row.failed,
        admin_telegram_id=row.admin_telegram_id,
        created_at=row.created_at,
        started_at=row.started_at,
        completed_at=row.completed_at,
    )


def _failure_from_row(row: Any) -> GeneralAnnouncementFailure:
    return GeneralAnnouncementFailure(
        telegram_id=row.telegram_id,
        error_reason=row.error_reason,
    )


class GeneralAnnouncementService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        *,
        send_interval_seconds: float = DEFAULT_SEND_INTERVAL_SECONDS,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._send_interval = send_interval_seconds

    def _require_admin(self, admin_telegram_id: int) -> None:
        if not self._settings.is_admin(admin_telegram_id):
            raise AdminRequired("Fitur ini hanya untuk admin.")

    # ------------------------------------------------------------------ admin

    async def count_recipients(self, admin_telegram_id: int) -> int:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            return await GeneralAnnouncementRepository(session).count_recipients()

    async def get_announcement(
        self, admin_telegram_id: int, announcement_id: int
    ) -> GeneralAnnouncementView | None:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            row = await GeneralAnnouncementRepository(session).get_announcement(announcement_id)
        return _view_from_row(row) if row is not None else None

    async def get_announcement_by_token(
        self, admin_telegram_id: int, request_token: str
    ) -> GeneralAnnouncementView | None:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            row = await GeneralAnnouncementRepository(session).get_by_request_token(request_token)
        return _view_from_row(row) if row is not None else None

    async def count_announcements(self, admin_telegram_id: int) -> int:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            return await GeneralAnnouncementRepository(session).count_announcements()

    async def list_announcements(
        self, admin_telegram_id: int, *, limit: int = 5, offset: int = 0
    ) -> list[GeneralAnnouncementView]:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            rows = await GeneralAnnouncementRepository(session).list_announcements(
                limit=limit, offset=offset
            )
        return [_view_from_row(row) for row in rows]

    async def list_failures(
        self, admin_telegram_id: int, announcement_id: int, *, limit: int = 5
    ) -> list[GeneralAnnouncementFailure]:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            rows = await GeneralAnnouncementRepository(session).list_failures(
                announcement_id, limit=limit
            )
        return [_failure_from_row(row) for row in rows]

    # ----------------------------------------------------------------- create

    async def create_announcement(
        self,
        admin_telegram_id: int,
        content: str,
        *,
        request_token: str | None = None,
    ) -> GeneralAnnouncementView:
        """Create (or return existing) announcement identified by request token."""
        self._require_admin(admin_telegram_id)
        validated_content = validate_announcement_content(content)
        token = (request_token or uuid4().hex).strip()
        if not token or len(token) > 64:
            raise ValidationError("Token pengumuman tidak valid.")

        async with self._session_factory() as session:
            repo = GeneralAnnouncementRepository(session)
            existing = await repo.get_by_request_token(token)
            if existing is not None:
                if existing.admin_telegram_id != admin_telegram_id:
                    raise ValidationError("Token pengumuman tidak valid.")
                return _view_from_row(existing)

            announcement = GeneralAnnouncement(
                content=validated_content,
                request_token=token,
                status="pending",
                admin_telegram_id=admin_telegram_id,
            )
            session.add(announcement)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                existing = await repo.get_by_request_token(token)
                if existing is None:
                    raise
                if existing.admin_telegram_id != admin_telegram_id:
                    raise ValidationError("Token pengumuman tidak valid.") from None
                return _view_from_row(existing)
            await session.refresh(announcement)
            return _view_from_row(announcement)

    # -------------------------------------------------------------- broadcast

    @staticmethod
    async def _try_lock(session: AsyncSession, announcement_id: int) -> bool:
        result = await session.execute(
            text("SELECT pg_try_advisory_lock(:ns, :key)"),
            {"ns": _ANNOUNCEMENT_LOCK_NAMESPACE, "key": announcement_id},
        )
        return bool(result.scalar_one())

    @staticmethod
    async def _release_lock(session: AsyncSession, announcement_id: int) -> None:
        await session.execute(
            text("SELECT pg_advisory_unlock(:ns, :key)"),
            {"ns": _ANNOUNCEMENT_LOCK_NAMESPACE, "key": announcement_id},
        )
        await session.commit()

    async def start_broadcast(
        self,
        announcement_id: int,
        bot: Bot,
        *,
        admin_telegram_id: int | None = None,
    ) -> GeneralAnnouncementReport:
        """Broadcast a pending announcement exactly once."""
        if admin_telegram_id is not None:
            self._require_admin(admin_telegram_id)

        async with self._session_factory() as lock_session:
            if not await self._try_lock(lock_session, announcement_id):
                raise ValidationError("Pengumuman sedang diproses.")
            try:
                async with self._session_factory() as session:
                    repo = GeneralAnnouncementRepository(session)
                    row = await repo.get_announcement(announcement_id, for_update=True)
                    if row is None:
                        raise ValidationError("Pengumuman tidak ditemukan.")
                    if admin_telegram_id is not None and row.admin_telegram_id != admin_telegram_id:
                        raise AdminRequired("Pengumuman ini milik admin lain.")
                    if row.status != "pending":
                        raise ValidationError(
                            "Pengumuman sudah diproses atau tidak dalam status pending."
                        )
                    now = datetime.now(UTC)
                    row.status = "in_progress"
                    row.started_at = now
                    recipients = await repo.all_recipient_telegram_ids()
                    bot_id = getattr(bot, "id", None)
                    if bot_id is not None:
                        recipients = [
                            telegram_id for telegram_id in recipients if telegram_id != int(bot_id)
                        ]
                    existing_count = await repo.count_deliveries(announcement_id)
                    if existing_count == 0:
                        await repo.add_pending_deliveries(announcement_id, recipients)
                        row.total_targets = len(recipients)
                    else:
                        row.total_targets = existing_count
                    await session.commit()

                try:
                    return await self._process_pending(announcement_id, bot)
                except Exception:
                    await self._mark_failed(announcement_id)
                    raise
            finally:
                await self._release_lock(lock_session, announcement_id)

    async def resume_broadcast(self, announcement_id: int, bot: Bot) -> GeneralAnnouncementReport:
        """Resume an interrupted in_progress announcement without resending sent rows."""
        async with self._session_factory() as lock_session:
            if not await self._try_lock(lock_session, announcement_id):
                raise ValidationError("Pengumuman sedang diproses.")
            try:
                async with self._session_factory() as session:
                    repo = GeneralAnnouncementRepository(session)
                    row = await repo.get_announcement(announcement_id, for_update=True)
                    if row is None:
                        raise ValidationError("Pengumuman tidak ditemukan.")
                    if row.status != "in_progress":
                        raise ValidationError("Pengumuman tidak sedang diproses.")
                try:
                    return await self._process_pending(announcement_id, bot)
                except Exception:
                    await self._mark_failed(announcement_id)
                    raise
            finally:
                await self._release_lock(lock_session, announcement_id)

    async def recover_interrupted(self, bot: Bot) -> list[GeneralAnnouncementReport]:
        """Resume interrupted general announcements.

        This is separate from shutdown recovery and never touches
        ``shutdown_announcements`` or triggers shutdown recovery.
        """
        async with self._session_factory() as session:
            ids = await GeneralAnnouncementRepository(session).list_in_progress_announcement_ids()
        reports: list[GeneralAnnouncementReport] = []
        for announcement_id in ids:
            try:
                reports.append(await self.resume_broadcast(announcement_id, bot))
            except Exception:  # noqa: BLE001 - isolate one announcement from others
                logger.exception(
                    "general_announcement_resume_failed",
                    extra={"announcement_id": announcement_id},
                )
        return reports

    async def _send_with_retry(self, bot: Bot, telegram_id: int, content: str) -> None:
        attempts = 0
        while True:
            try:
                await bot.send_message(
                    chat_id=telegram_id,
                    text=content,
                    parse_mode=None,
                )
                return
            except TelegramRetryAfter as exc:
                attempts += 1
                if attempts > _MAX_RETRY_AFTER_ATTEMPTS:
                    raise
                wait_seconds = max(0, int(exc.retry_after))
                logger.warning(
                    "general_announcement_retry_after",
                    extra={
                        "telegram_id": telegram_id,
                        "retry_after": wait_seconds,
                        "attempt": attempts,
                    },
                )
                await asyncio.sleep(wait_seconds)

    async def _record_sent(self, delivery_id: int, sent_at: datetime) -> None:
        async with self._session_factory() as session:
            await GeneralAnnouncementRepository(session).mark_delivery_sent(delivery_id, sent_at)
            await session.commit()

    async def _record_failed(self, delivery_id: int, error_reason: str) -> None:
        async with self._session_factory() as session:
            await GeneralAnnouncementRepository(session).mark_delivery_failed(
                delivery_id, error_reason
            )
            await session.commit()

    async def _mark_failed(self, announcement_id: int) -> None:
        try:
            async with self._session_factory() as session:
                repo = GeneralAnnouncementRepository(session)
                row = await repo.get_announcement(announcement_id, for_update=True)
                if row is None:
                    return
                counts = await repo.count_deliveries_by_status(announcement_id)
                row.successful = counts.get("sent", 0)
                row.failed = counts.get("failed", 0)
                row.total_targets = await repo.count_deliveries(announcement_id)
                row.status = "failed"
                row.completed_at = datetime.now(UTC)
                await session.commit()
        except Exception:  # noqa: BLE001 - best-effort status recording
            logger.exception(
                "general_announcement_mark_failed_error",
                extra={"announcement_id": announcement_id},
            )

    async def _process_pending(self, announcement_id: int, bot: Bot) -> GeneralAnnouncementReport:
        async with self._session_factory() as session:
            repo = GeneralAnnouncementRepository(session)
            row = await repo.get_announcement(announcement_id)
            if row is None:
                raise ValidationError("Pengumuman tidak ditemukan.")
            content = row.content
            pending_rows = await repo.list_pending_deliveries(announcement_id)
            pending = [(item.id, item.telegram_id) for item in pending_rows]

        for index, (delivery_id, telegram_id) in enumerate(pending):
            try:
                await self._send_with_retry(bot, telegram_id, content)
            except TelegramAPIError as exc:
                error_reason = type(exc).__name__
                logger.warning(
                    "general_announcement_send_failed",
                    extra={
                        "announcement_id": announcement_id,
                        "telegram_id": telegram_id,
                        "error_type": error_reason,
                    },
                )
                await self._record_failed(delivery_id, error_reason)
            except Exception:  # noqa: BLE001 - isolate per recipient
                logger.exception(
                    "general_announcement_send_unexpected_failed",
                    extra={
                        "announcement_id": announcement_id,
                        "telegram_id": telegram_id,
                    },
                )
                await self._record_failed(delivery_id, "UnexpectedError")
            else:
                await self._record_sent(delivery_id, datetime.now(UTC))

            if index + 1 < len(pending) and self._send_interval > 0:
                await asyncio.sleep(self._send_interval)

        async with self._session_factory() as session:
            repo = GeneralAnnouncementRepository(session)
            row = await repo.get_announcement(announcement_id, for_update=True)
            if row is None:
                raise ValidationError("Pengumuman hilang saat broadcast.")
            counts = await repo.count_deliveries_by_status(announcement_id)
            pending_count = counts.get("pending", 0)
            row.total_targets = await repo.count_deliveries(announcement_id)
            row.successful = counts.get("sent", 0)
            row.failed = counts.get("failed", 0)
            if pending_count == 0:
                row.status = "completed"
                row.completed_at = datetime.now(UTC)
            failure_rows = await repo.list_failures(announcement_id, limit=1000)
            failures = [_failure_from_row(item) for item in failure_rows]
            await session.commit()
            report = GeneralAnnouncementReport(
                announcement_id=row.id,
                content=row.content,
                status=row.status,
                total_targets=row.total_targets,
                successful=row.successful,
                failed=row.failed,
                admin_telegram_id=row.admin_telegram_id,
                created_at=row.created_at,
                started_at=row.started_at,
                completed_at=row.completed_at,
                failures=failures,
            )
        return report
