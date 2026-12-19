"""Data access for blocks and reports."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.database.models import Block, Profile, Report, User


class ModerationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_block_if_absent(self, blocker_id: int, blocked_id: int) -> bool:
        statement = (
            pg_insert(Block)
            .values(blocker_id=blocker_id, blocked_id=blocked_id)
            .on_conflict_do_nothing(index_elements=["blocker_id", "blocked_id"])
            .returning(Block.id)
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none() is not None

    async def delete_block(self, blocker_id: int, blocked_id: int) -> bool:
        statement = (
            delete(Block)
            .where(Block.blocker_id == blocker_id, Block.blocked_id == blocked_id)
            .returning(Block.id)
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none() is not None

    async def list_blocks_for_blocker(
        self, blocker_id: int, *, limit: int, offset: int
    ) -> list[tuple[Block, Profile]]:
        statement = (
            select(Block, Profile)
            .join(Profile, Profile.user_id == Block.blocked_id)
            .where(Block.blocker_id == blocker_id)
            .order_by(Block.created_at.desc(), Block.id.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self._session.execute(statement)
        return [(row[0], row[1]) for row in result.all()]

    async def count_blocks_for_blocker(self, blocker_id: int) -> int:
        result = await self._session.execute(
            select(func.count(Block.id)).where(Block.blocker_id == blocker_id)
        )
        return int(result.scalar_one())

    async def get_block_for_blocker(
        self, blocker_id: int, blocked_id: int
    ) -> tuple[Block, Profile] | None:
        statement = (
            select(Block, Profile)
            .join(Profile, Profile.user_id == Block.blocked_id)
            .where(Block.blocker_id == blocker_id, Block.blocked_id == blocked_id)
        )
        result = await self._session.execute(statement)
        row = result.first()
        if row is None:
            return None
        return row[0], row[1]

    async def has_open_report(self, reporter_id: int, reported_user_id: int) -> bool:
        result = await self._session.execute(
            select(Report.id)
            .where(
                Report.reporter_id == reporter_id,
                Report.reported_user_id == reported_user_id,
                Report.status == "open",
            )
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def count_reports_since(self, reporter_id: int, since: datetime) -> int:
        result = await self._session.execute(
            select(func.count(Report.id)).where(
                Report.reporter_id == reporter_id, Report.created_at >= since
            )
        )
        return int(result.scalar_one())

    async def add_report(self, report: Report) -> Report:
        self._session.add(report)
        await self._session.flush()
        return report

    async def get_report(
        self, report_id: int, *, for_update: bool = False
    ) -> Report | None:
        if not for_update:
            return await self._session.get(Report, report_id)
        result = await self._session.execute(
            select(Report).where(Report.id == report_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def list_reports_by_status(
        self, status: str, limit: int = 20, offset: int = 0
    ) -> list[tuple[Report, User, User, Profile | None, Profile | None]]:
        reporter = aliased(User)
        reported = aliased(User)
        reporter_profile = aliased(Profile)
        reported_profile = aliased(Profile)
        statement = (
            select(Report, reporter, reported, reporter_profile, reported_profile)
            .join(reporter, reporter.id == Report.reporter_id)
            .join(reported, reported.id == Report.reported_user_id)
            .outerjoin(reporter_profile, reporter_profile.user_id == reporter.id)
            .outerjoin(reported_profile, reported_profile.user_id == reported.id)
            .where(Report.status == status)
            .order_by(Report.created_at.asc(), Report.id.asc())
            .offset(offset)
            .limit(limit)
        )
        result = await self._session.execute(statement)
        return [(row[0], row[1], row[2], row[3], row[4]) for row in result.all()]

    async def get_report_row(
        self, report_id: int
    ) -> tuple[Report, User, User, Profile | None, Profile | None] | None:
        reporter = aliased(User)
        reported = aliased(User)
        reporter_profile = aliased(Profile)
        reported_profile = aliased(Profile)
        statement = (
            select(Report, reporter, reported, reporter_profile, reported_profile)
            .join(reporter, reporter.id == Report.reporter_id)
            .join(reported, reported.id == Report.reported_user_id)
            .outerjoin(reporter_profile, reporter_profile.user_id == reporter.id)
            .outerjoin(reported_profile, reported_profile.user_id == reported.id)
            .where(Report.id == report_id)
        )
        result = await self._session.execute(statement)
        row = result.first()
        if row is None:
            return None
        return (row[0], row[1], row[2], row[3], row[4])

    async def list_reports_for_user(
        self, user_id: int, limit: int = 10
    ) -> list[Report]:
        result = await self._session.execute(
            select(Report)
            .where(
                (Report.reporter_id == user_id)
                | (Report.reported_user_id == user_id)
            )
            .order_by(Report.created_at.desc(), Report.id.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count_reports_by_status(self, status: str) -> int:
        result = await self._session.execute(
            select(func.count(Report.id)).where(Report.status == status)
        )
        return int(result.scalar_one())
