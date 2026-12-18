"""Aggregate queries for administration."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Match, Profile, Report, User


class AdministrationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def count_users(self) -> int:
        result = await self._session.execute(select(func.count(User.id)))
        return int(result.scalar_one())

    async def count_verified_users(self) -> int:
        result = await self._session.execute(
            select(func.count(User.id)).where(User.email_verified.is_(True))
        )
        return int(result.scalar_one())

    async def count_profiles(self) -> int:
        result = await self._session.execute(select(func.count(Profile.id)))
        return int(result.scalar_one())

    async def count_active_matches(self) -> int:
        result = await self._session.execute(
            select(func.count(Match.id)).where(Match.status == "active")
        )
        return int(result.scalar_one())

    async def count_open_reports(self) -> int:
        result = await self._session.execute(
            select(func.count(Report.id)).where(Report.status == "open")
        )
        return int(result.scalar_one())
