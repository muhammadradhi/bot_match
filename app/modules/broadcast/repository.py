"""Data access for shutdown announcements and broadcast delivery status."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    BroadcastDeliveryStatus,
    ShutdownAnnouncement,
    User,
)


class BroadcastRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_announcement(self, announcement: ShutdownAnnouncement) -> ShutdownAnnouncement:
        self._session.add(announcement)
        await self._session.flush()
        return announcement

    async def get_announcement(
        self, announcement_id: int, *, for_update: bool = False
    ) -> ShutdownAnnouncement | None:
        statement = select(ShutdownAnnouncement).where(ShutdownAnnouncement.id == announcement_id)
        if for_update:
            statement = statement.with_for_update()
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def claim_recovery(self) -> ShutdownAnnouncement | None:
        """Atomically claim one announcement awaiting recovery.

        Uses ``FOR UPDATE SKIP LOCKED`` so concurrent startup processes never
        run the same recovery twice. Announcements already marked
        ``completed`` recovery are skipped; interrupted (``in_progress``)
        recoveries are reclaimed and resumed.
        """
        statement = (
            select(ShutdownAnnouncement)
            .where(
                ShutdownAnnouncement.status == "completed",
                ShutdownAnnouncement.recovery_status.in_(("none", "pending", "in_progress")),
            )
            .order_by(ShutdownAnnouncement.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        result = await self._session.execute(statement)
        row = result.scalar_one_or_none()
        if row is None:
            return None
        row.recovery_status = "in_progress"
        row.recovery_started_at = datetime.now(UTC)
        await self._session.flush()
        return row

    async def record_delivery(
        self,
        *,
        announcement_id: int,
        telegram_id: int,
        delivery_type: str,
        status: str,
        error_reason: str | None = None,
        sent_at: datetime | None = None,
    ) -> BroadcastDeliveryStatus:
        delivery = BroadcastDeliveryStatus(
            announcement_id=announcement_id,
            telegram_id=telegram_id,
            delivery_type=delivery_type,
            status=status,
            error_reason=error_reason,
            sent_at=sent_at,
        )
        self._session.add(delivery)
        await self._session.flush()
        return delivery

    async def mark_delivery_sent(
        self,
        *,
        announcement_id: int,
        telegram_id: int,
        delivery_type: str,
        sent_at: datetime,
    ) -> None:
        await self._session.execute(
            update(BroadcastDeliveryStatus)
            .where(
                BroadcastDeliveryStatus.announcement_id == announcement_id,
                BroadcastDeliveryStatus.telegram_id == telegram_id,
                BroadcastDeliveryStatus.delivery_type == delivery_type,
            )
            .values(status="sent", sent_at=sent_at)
        )

    async def mark_delivery_failed(
        self,
        *,
        announcement_id: int,
        telegram_id: int,
        delivery_type: str,
        error_reason: str,
    ) -> None:
        await self._session.execute(
            update(BroadcastDeliveryStatus)
            .where(
                BroadcastDeliveryStatus.announcement_id == announcement_id,
                BroadcastDeliveryStatus.telegram_id == telegram_id,
                BroadcastDeliveryStatus.delivery_type == delivery_type,
            )
            .values(status="failed", error_reason=error_reason)
        )

    async def upsert_delivery(
        self,
        *,
        announcement_id: int,
        telegram_id: int,
        delivery_type: str,
        status: str,
        error_reason: str | None = None,
        sent_at: datetime | None = None,
    ) -> None:
        """Insert or update a delivery row idempotently."""
        existing = await self._session.execute(
            select(BroadcastDeliveryStatus).where(
                BroadcastDeliveryStatus.announcement_id == announcement_id,
                BroadcastDeliveryStatus.telegram_id == telegram_id,
                BroadcastDeliveryStatus.delivery_type == delivery_type,
            )
        )
        row = existing.scalar_one_or_none()
        if row is None:
            self._session.add(
                BroadcastDeliveryStatus(
                    announcement_id=announcement_id,
                    telegram_id=telegram_id,
                    delivery_type=delivery_type,
                    status=status,
                    error_reason=error_reason,
                    sent_at=sent_at,
                )
            )
        else:
            row.status = status
            row.error_reason = error_reason
            row.sent_at = sent_at
        await self._session.flush()

    async def get_unsent_recovery_recipients(
        self, announcement_id: int, limit: int = 1000, offset: int = 0
    ) -> Sequence[int]:
        """Telegram IDs that still need a recovery delivery.

        Recipients already marked ``sent`` for delivery type ``recovery`` are
        skipped so an interrupted recovery can be resumed without duplicates.
        """
        sent_subquery = select(BroadcastDeliveryStatus.telegram_id).where(
            BroadcastDeliveryStatus.announcement_id == announcement_id,
            BroadcastDeliveryStatus.delivery_type == "recovery",
            BroadcastDeliveryStatus.status == "sent",
        )
        statement = (
            select(BroadcastDeliveryStatus.telegram_id)
            .where(BroadcastDeliveryStatus.announcement_id == announcement_id)
            .where(BroadcastDeliveryStatus.delivery_type == "recovery")
            .where(BroadcastDeliveryStatus.telegram_id.notin_(sent_subquery))
            .order_by(BroadcastDeliveryStatus.telegram_id.asc())
            .offset(offset)
            .limit(limit)
        )
        result = await self._session.execute(statement)
        return [row[0] for row in result.all()]

    async def get_sent_telegram_ids(self, announcement_id: int, delivery_type: str) -> set[int]:
        statement = select(BroadcastDeliveryStatus.telegram_id).where(
            BroadcastDeliveryStatus.announcement_id == announcement_id,
            BroadcastDeliveryStatus.delivery_type == delivery_type,
            BroadcastDeliveryStatus.status == "sent",
        )
        result = await self._session.execute(statement)
        return {row[0] for row in result.all()}

    async def all_recipient_telegram_ids(self) -> list[int]:
        statement = select(User.telegram_id).distinct().order_by(User.telegram_id.asc())
        result = await self._session.execute(statement)
        return [int(row[0]) for row in result.all()]

    async def count_deliveries(
        self,
        announcement_id: int,
        delivery_type: str,
        status: str,
    ) -> int:
        statement = select(func.count(BroadcastDeliveryStatus.id)).where(
            BroadcastDeliveryStatus.announcement_id == announcement_id,
            BroadcastDeliveryStatus.delivery_type == delivery_type,
            BroadcastDeliveryStatus.status == status,
        )
        result = await self._session.execute(statement)
        return int(result.scalar_one())

    async def list_failures(
        self,
        announcement_id: int,
        delivery_type: str,
        limit: int = 50,
    ) -> list[BroadcastDeliveryStatus]:
        statement = (
            select(BroadcastDeliveryStatus)
            .where(
                BroadcastDeliveryStatus.announcement_id == announcement_id,
                BroadcastDeliveryStatus.delivery_type == delivery_type,
                BroadcastDeliveryStatus.status == "failed",
            )
            .order_by(BroadcastDeliveryStatus.id.asc())
            .limit(limit)
        )
        result = await self._session.execute(statement)
        return list(result.scalars().all())

    async def count_pending_recovery(self) -> int:
        statement = select(func.count(ShutdownAnnouncement.id)).where(
            ShutdownAnnouncement.status == "completed",
            ShutdownAnnouncement.recovery_status.in_(("none", "pending")),
        )
        result = await self._session.execute(statement)
        return int(result.scalar_one())

    async def delete_announcement(self, announcement_id: int) -> None:
        await self._session.execute(
            delete(ShutdownAnnouncement).where(ShutdownAnnouncement.id == announcement_id)
        )
        await self._session.flush()
