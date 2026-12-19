"""Data access for likes, passes, and block lookups."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Block, Like, Pass, User


class LikesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_users(self, user_ids: list[int]) -> None:
        """Lock user rows in a deterministic order to serialize matching."""
        await self._session.execute(
            select(User.id)
            .where(User.id.in_(sorted(set(user_ids))))
            .order_by(User.id)
            .with_for_update()
        )

    async def get_like(self, sender_id: int, receiver_id: int) -> Like | None:
        result = await self._session.execute(
            select(Like).where(Like.sender_id == sender_id, Like.receiver_id == receiver_id)
        )
        return result.scalar_one_or_none()

    async def add_like_if_absent(
        self, sender_id: int, receiver_id: int, note: str | None = None
    ) -> bool:
        statement = (
            pg_insert(Like)
            .values(sender_id=sender_id, receiver_id=receiver_id, note=note)
            .on_conflict_do_nothing(index_elements=["sender_id", "receiver_id"])
            .returning(Like.id)
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none() is not None

    async def count_likes_since(self, sender_id: int, since: datetime) -> int:
        result = await self._session.execute(
            select(func.count(Like.id)).where(Like.sender_id == sender_id, Like.created_at >= since)
        )
        return int(result.scalar_one())

    async def get_pass(self, sender_id: int, receiver_id: int) -> Pass | None:
        result = await self._session.execute(
            select(Pass).where(Pass.sender_id == sender_id, Pass.receiver_id == receiver_id)
        )
        return result.scalar_one_or_none()

    async def add_pass_if_absent(self, sender_id: int, receiver_id: int) -> bool:
        statement = (
            pg_insert(Pass)
            .values(sender_id=sender_id, receiver_id=receiver_id)
            .on_conflict_do_nothing(index_elements=["sender_id", "receiver_id"])
            .returning(Pass.id)
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none() is not None

    async def has_block_between(self, user_a: int, user_b: int) -> bool:
        result = await self._session.execute(
            select(Block.id)
            .where(
                or_(
                    and_(Block.blocker_id == user_a, Block.blocked_id == user_b),
                    and_(Block.blocker_id == user_b, Block.blocked_id == user_a),
                )
            )
            .limit(1)
        )
        return result.scalar_one_or_none() is not None
