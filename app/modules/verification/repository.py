"""Data access for Campus Outfit verification submissions."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import VerificationStatus
from app.database.models import CampusOutfitVerification, User


class VerificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_latest(
        self, user_id: int, *, for_update: bool = False
    ) -> CampusOutfitVerification | None:
        statement = (
            select(CampusOutfitVerification)
            .where(CampusOutfitVerification.user_id == user_id)
            .order_by(
                CampusOutfitVerification.submitted_at.desc(),
                CampusOutfitVerification.id.desc(),
            )
            .limit(1)
        )
        if for_update:
            statement = statement.with_for_update()
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_id(
        self, verification_id: int, *, for_update: bool = False
    ) -> CampusOutfitVerification | None:
        if not for_update:
            return await self._session.get(CampusOutfitVerification, verification_id)
        result = await self._session.execute(
            select(CampusOutfitVerification)
            .where(CampusOutfitVerification.id == verification_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def get_pending_for_user(self, user_id: int) -> CampusOutfitVerification | None:
        latest = await self.get_latest(user_id)
        if latest is not None and latest.status == VerificationStatus.PENDING_REVIEW.value:
            return latest
        return None

    async def is_approved(self, user_id: int) -> bool:
        statement = select(
            exists().where(
                CampusOutfitVerification.user_id == user_id,
                CampusOutfitVerification.status == VerificationStatus.APPROVED.value,
            )
        )
        result = await self._session.execute(statement)
        return bool(result.scalar_one())

    async def add(
        self, verification: CampusOutfitVerification
    ) -> CampusOutfitVerification:
        self._session.add(verification)
        await self._session.flush()
        return verification

    async def list_pending(
        self, limit: int = 20, offset: int = 0
    ) -> list[CampusOutfitVerification]:
        result = await self._session.execute(
            select(CampusOutfitVerification)
            .where(
                CampusOutfitVerification.status == VerificationStatus.PENDING_REVIEW.value
            )
            .order_by(
                CampusOutfitVerification.submitted_at.asc(),
                CampusOutfitVerification.id.asc(),
            )
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count_pending(self) -> int:
        result = await self._session.execute(
            select(func.count(CampusOutfitVerification.id)).where(
                CampusOutfitVerification.status == VerificationStatus.PENDING_REVIEW.value
            )
        )
        return int(result.scalar_one())

    async def list_pending_before(
        self, cutoff: datetime, *, user_id: int | None = None, limit: int = 100
    ) -> list[CampusOutfitVerification]:
        statement = (
            select(CampusOutfitVerification)
            .where(
                CampusOutfitVerification.status == VerificationStatus.PENDING_REVIEW.value,
                CampusOutfitVerification.submitted_at <= cutoff,
            )
            .order_by(
                CampusOutfitVerification.submitted_at.asc(),
                CampusOutfitVerification.id.asc(),
            )
            .limit(limit)
        )
        if user_id is not None:
            statement = statement.where(CampusOutfitVerification.user_id == user_id)
        result = await self._session.execute(statement.with_for_update())
        return list(result.scalars().all())

    async def list_decided_with_evidence(
        self, limit: int = 100
    ) -> list[CampusOutfitVerification]:
        result = await self._session.execute(
            select(CampusOutfitVerification)
            .where(
                CampusOutfitVerification.status
                != VerificationStatus.PENDING_REVIEW.value,
                CampusOutfitVerification.storage_key.is_not(None),
            )
            .order_by(
                CampusOutfitVerification.decided_at.asc(),
                CampusOutfitVerification.id.asc(),
            )
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_user(self, user_id: int) -> User | None:
        return await self._session.get(User, user_id)

    async def lock_user(self, user_id: int) -> User | None:
        result = await self._session.execute(
            select(User).where(User.id == user_id).with_for_update()
        )
        return result.scalar_one_or_none()
