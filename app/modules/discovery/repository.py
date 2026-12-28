"""Candidate discovery queries and persistent filter access."""

from __future__ import annotations

from sqlalchemy import and_, delete, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.constants import AccountStatus, MatchStatus, VerificationStatus
from app.database.models import (
    Block,
    CampusOutfitVerification,
    DiscoveryFilter,
    Like,
    Match,
    Pass,
    Profile,
    User,
)


class DiscoveryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_filter(self, user_id: int) -> DiscoveryFilter | None:
        result = await self._session.execute(
            select(DiscoveryFilter)
            .where(DiscoveryFilter.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def upsert_filter(
        self,
        user_id: int,
        *,
        faculties: list[str],
        academic_years: list[int],
        genders: list[str],
        preferences: list[str],
    ) -> DiscoveryFilter:
        statement = (
            pg_insert(DiscoveryFilter)
            .values(
                user_id=user_id,
                faculties=faculties,
                academic_years=academic_years,
                genders=genders,
                preferences=preferences,
            )
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={
                    "faculties": faculties,
                    "academic_years": academic_years,
                    "genders": genders,
                    "preferences": preferences,
                    "updated_at": func.now(),
                },
            )
        )
        await self._session.execute(statement)
        await self._session.flush()
        row = await self.get_filter(user_id)
        assert row is not None
        return row

    async def reset_filter(self, user_id: int) -> None:
        await self._session.execute(
            delete(DiscoveryFilter).where(DiscoveryFilter.user_id == user_id)
        )

    async def next_candidate(
        self,
        viewer_id: int,
        *,
        faculties: tuple[str, ...] = (),
        academic_years: tuple[int, ...] = (),
        genders: tuple[str, ...] = (),
        preferences: tuple[str, ...] = (),
    ) -> tuple[Profile, int] | None:
        viewer_like = aliased(Like, name="viewer_like")
        stale_unmatched_match = (
            exists()
            .where(
                Match.status == MatchStatus.UNMATCHED.value,
                or_(
                    and_(Match.user_one_id == viewer_id, Match.user_two_id == User.id),
                    and_(Match.user_one_id == User.id, Match.user_two_id == viewer_id),
                ),
                Match.updated_at >= viewer_like.created_at,
            )
            .correlate(viewer_like, User)
        )
        liked = exists().where(
            viewer_like.sender_id == viewer_id,
            viewer_like.receiver_id == User.id,
            ~stale_unmatched_match,
        )
        passed = exists().where(Pass.sender_id == viewer_id, Pass.receiver_id == User.id)
        viewer_blocked_candidate = exists().where(
            Block.blocker_id == viewer_id, Block.blocked_id == User.id
        )
        candidate_blocked_viewer = exists().where(
            Block.blocker_id == User.id, Block.blocked_id == viewer_id
        )
        approved = exists().where(
            CampusOutfitVerification.user_id == User.id,
            CampusOutfitVerification.status == VerificationStatus.APPROVED.value,
        )

        conditions = [
            User.id != viewer_id,
            User.account_status == AccountStatus.ACTIVE.value,
            User.discovery_enabled.is_(True),
            ~liked,
            ~passed,
            ~viewer_blocked_candidate,
            ~candidate_blocked_viewer,
            approved,
        ]
        if faculties:
            conditions.append(Profile.faculty.in_(faculties))
        if academic_years:
            conditions.append(Profile.academic_year.in_(academic_years))
        if genders:
            conditions.append(Profile.gender.in_(genders))
        if preferences:
            conditions.append(Profile.preference.in_(preferences))

        statement = (
            select(Profile, User.id)
            .join(User, User.id == Profile.user_id)
            .where(*conditions)
            .order_by(func.random())
            .limit(1)
        )
        result = await self._session.execute(statement)
        row = result.first()
        if row is None:
            return None
        profile, user_id = row
        return profile, user_id
