"""Data access for general announcements and their delivery rows."""

from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    GeneralAnnouncement,
    GeneralAnnouncementDelivery,
    User,
)
from app.modules.broadcast.recipients import all_recipient_telegram_ids


class GeneralAnnouncementRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_announcement(self, announcement: GeneralAnnouncement) -> GeneralAnnouncement:
        self._session.add(announcement)
        await self._session.flush()
        return announcement

    async def get_announcement(
        self, announcement_id: int, *, for_update: bool = False
    ) -> GeneralAnnouncement | None:
        statement = select(GeneralAnnouncement).where(GeneralAnnouncement.id == announcement_id)
        if for_update:
            statement = statement.with_for_update()
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_request_token(self, request_token: str) -> GeneralAnnouncement | None:
        result = await self._session.execute(
            select(GeneralAnnouncement).where(GeneralAnnouncement.request_token == request_token)
        )
        return result.scalar_one_or_none()

    async def count_announcements(self) -> int:
        result = await self._session.execute(select(func.count(GeneralAnnouncement.id)))
        return int(result.scalar_one())

    async def list_announcements(
        self, *, limit: int = 5, offset: int = 0
    ) -> list[GeneralAnnouncement]:
        result = await self._session.execute(
            select(GeneralAnnouncement)
            .order_by(GeneralAnnouncement.created_at.desc(), GeneralAnnouncement.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def all_recipient_telegram_ids(self) -> list[int]:
        return await all_recipient_telegram_ids(self._session)

    async def count_recipients(self) -> int:
        result = await self._session.execute(select(func.count(func.distinct(User.telegram_id))))
        return int(result.scalar_one())

    async def add_pending_deliveries(self, announcement_id: int, telegram_ids: list[int]) -> None:
        self._session.add_all(
            [
                GeneralAnnouncementDelivery(
                    announcement_id=announcement_id,
                    telegram_id=telegram_id,
                    status="pending",
                )
                for telegram_id in telegram_ids
            ]
        )
        await self._session.flush()

    async def count_deliveries(self, announcement_id: int) -> int:
        result = await self._session.execute(
            select(func.count(GeneralAnnouncementDelivery.id)).where(
                GeneralAnnouncementDelivery.announcement_id == announcement_id
            )
        )
        return int(result.scalar_one())

    async def list_pending_deliveries(
        self, announcement_id: int
    ) -> list[GeneralAnnouncementDelivery]:
        result = await self._session.execute(
            select(GeneralAnnouncementDelivery)
            .where(
                GeneralAnnouncementDelivery.announcement_id == announcement_id,
                GeneralAnnouncementDelivery.status == "pending",
            )
            .order_by(GeneralAnnouncementDelivery.id.asc())
        )
        return list(result.scalars().all())

    async def mark_delivery_sent(self, delivery_id: int, sent_at) -> None:
        await self._session.execute(
            update(GeneralAnnouncementDelivery)
            .where(GeneralAnnouncementDelivery.id == delivery_id)
            .values(status="sent", error_reason=None, sent_at=sent_at)
        )

    async def mark_delivery_failed(self, delivery_id: int, error_reason: str) -> None:
        await self._session.execute(
            update(GeneralAnnouncementDelivery)
            .where(GeneralAnnouncementDelivery.id == delivery_id)
            .values(status="failed", error_reason=error_reason, sent_at=None)
        )

    async def count_deliveries_by_status(self, announcement_id: int) -> dict[str, int]:
        result = await self._session.execute(
            select(
                GeneralAnnouncementDelivery.status,
                func.count(GeneralAnnouncementDelivery.id),
            )
            .where(GeneralAnnouncementDelivery.announcement_id == announcement_id)
            .group_by(GeneralAnnouncementDelivery.status)
        )
        return {str(status): int(count) for status, count in result.all()}

    async def list_failures(
        self, announcement_id: int, *, limit: int = 50
    ) -> list[GeneralAnnouncementDelivery]:
        result = await self._session.execute(
            select(GeneralAnnouncementDelivery)
            .where(
                GeneralAnnouncementDelivery.announcement_id == announcement_id,
                GeneralAnnouncementDelivery.status == "failed",
            )
            .order_by(GeneralAnnouncementDelivery.id.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def list_in_progress_announcement_ids(self) -> list[int]:
        result = await self._session.execute(
            select(GeneralAnnouncement.id)
            .where(GeneralAnnouncement.status == "in_progress")
            .order_by(GeneralAnnouncement.created_at.asc(), GeneralAnnouncement.id.asc())
        )
        return [int(row[0]) for row in result.all()]
