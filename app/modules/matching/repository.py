"""Data access for matches."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Match, Profile, User


def canonical_pair(user_a: int, user_b: int) -> tuple[int, int]:
    return (user_a, user_b) if user_a < user_b else (user_b, user_a)


class MatchingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_if_absent(self, user_a: int, user_b: int) -> tuple[Match, bool]:
        one, two = canonical_pair(user_a, user_b)
        statement = (
            pg_insert(Match)
            .values(user_one_id=one, user_two_id=two, status="active")
            .on_conflict_do_nothing(index_elements=["user_one_id", "user_two_id"])
            .returning(Match.id)
        )
        result = await self._session.execute(statement)
        inserted_id = result.scalar_one_or_none()
        if inserted_id is not None:
            match = await self._session.get(Match, inserted_id)
            assert match is not None
            return match, True
        existing = await self._session.execute(
            select(Match).where(Match.user_one_id == one, Match.user_two_id == two)
        )
        match = existing.scalar_one()
        return match, False

    async def get_by_id(self, match_id: int) -> Match | None:
        return await self._session.get(Match, match_id)

    async def get_between(self, user_a: int, user_b: int) -> Match | None:
        one, two = canonical_pair(user_a, user_b)
        result = await self._session.execute(
            select(Match).where(Match.user_one_id == one, Match.user_two_id == two)
        )
        return result.scalar_one_or_none()

    async def list_active_for_user(self, user_id: int) -> list[Match]:
        result = await self._session.execute(
            select(Match)
            .where(
                Match.status == "active",
                or_(Match.user_one_id == user_id, Match.user_two_id == user_id),
            )
            .order_by(Match.matched_at.desc(), Match.id.desc())
        )
        return list(result.scalars().all())

    async def get_other_profile(self, user_id: int) -> tuple[int, Profile] | None:
        result = await self._session.execute(
            select(User.id, Profile)
            .join(Profile, Profile.user_id == User.id)
            .where(User.id == user_id)
        )
        row = result.first()
        if row is None:
            return None
        return row[0], row[1]

    async def get_user_and_profile(self, user_id: int) -> tuple[User, Profile] | None:
        result = await self._session.execute(
            select(User, Profile)
            .join(Profile, Profile.user_id == User.id)
            .where(User.id == user_id)
        )
        row = result.first()
        if row is None:
            return None
        return row[0], row[1]

    async def unmatch_pair(self, user_a: int, user_b: int, at: datetime) -> None:
        one, two = canonical_pair(user_a, user_b)
        await self._session.execute(
            update(Match)
            .where(
                Match.user_one_id == one,
                Match.user_two_id == two,
                Match.status == "active",
            )
            .values(
                status="unmatched",
                updated_at=at,
            )
        )

    async def delete_match(self, user_a: int, user_b: int) -> None:
        one, two = canonical_pair(user_a, user_b)
        await self._session.execute(
            delete(Match).where(
                Match.user_one_id == one, Match.user_two_id == two
            )
        )
