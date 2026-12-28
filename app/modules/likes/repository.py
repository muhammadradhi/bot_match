"""Data access for likes, passes, and block lookups."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import and_, delete, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.constants import AccountStatus, MatchStatus, VerificationStatus
from app.database.models import (
    Block,
    CampusOutfitVerification,
    Like,
    Match,
    Pass,
    Profile,
    User,
)


def _incoming_like_query(receiver_id: int):
    incoming = aliased(Like, name="incoming_like")
    sender = aliased(User, name="incoming_sender")

    def pair_match() -> object:
        return or_(
            and_(Match.user_one_id == receiver_id, Match.user_two_id == incoming.sender_id),
            and_(Match.user_one_id == incoming.sender_id, Match.user_two_id == receiver_id),
        )

    incoming_stale = exists().where(
        Match.status == MatchStatus.UNMATCHED.value,
        pair_match(),
        Match.updated_at >= incoming.created_at,
    )
    reciprocal_like = aliased(Like, name="reciprocal_like")
    reciprocal_stale = exists().where(
        Match.status == MatchStatus.UNMATCHED.value,
        pair_match(),
        Match.updated_at >= reciprocal_like.created_at,
    ).correlate(incoming, reciprocal_like)
    reciprocal = exists().where(
        reciprocal_like.sender_id == receiver_id,
        reciprocal_like.receiver_id == incoming.sender_id,
        ~reciprocal_stale,
    )
    passed = exists().where(
        Pass.sender_id == receiver_id,
        Pass.receiver_id == incoming.sender_id,
    )
    blocked_by_receiver = exists().where(
        Block.blocker_id == receiver_id,
        Block.blocked_id == incoming.sender_id,
    )
    blocked_receiver = exists().where(
        Block.blocker_id == incoming.sender_id,
        Block.blocked_id == receiver_id,
    )
    matched_active = exists().where(
        Match.status == MatchStatus.ACTIVE.value,
        pair_match(),
    )
    sender_approved = exists().where(
        CampusOutfitVerification.user_id == incoming.sender_id,
        CampusOutfitVerification.status == VerificationStatus.APPROVED.value,
    )
    conditions = [
        incoming.receiver_id == receiver_id,
        incoming.sender_id != receiver_id,
        sender.account_status == AccountStatus.ACTIVE.value,
        sender.telegram_username.is_not(None),
        ~incoming_stale,
        ~reciprocal,
        ~passed,
        ~blocked_by_receiver,
        ~blocked_receiver,
        ~matched_active,
        sender_approved,
    ]
    base = (
        select(incoming)
        .join(sender, sender.id == incoming.sender_id)
        .join(Profile, Profile.user_id == incoming.sender_id)
        .where(*conditions)
    )
    return incoming, sender, conditions, base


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

    async def delete_like(self, sender_id: int, receiver_id: int) -> bool:
        statement = (
            delete(Like)
            .where(Like.sender_id == sender_id, Like.receiver_id == receiver_id)
            .returning(Like.id)
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none() is not None

    async def add_like_if_absent(
        self, sender_id: int, receiver_id: int, note: str | None = None
    ) -> int | None:
        statement = (
            pg_insert(Like)
            .values(sender_id=sender_id, receiver_id=receiver_id, note=note)
            .on_conflict_do_nothing(index_elements=["sender_id", "receiver_id"])
            .returning(Like.id)
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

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

    async def list_incoming_likes(
        self, receiver_id: int, *, limit: int, offset: int
    ) -> list[Like]:
        incoming, _, _, base = _incoming_like_query(receiver_id)
        result = await self._session.execute(
            base.order_by(incoming.created_at.asc(), incoming.id.asc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count_incoming_likes(self, receiver_id: int) -> int:
        incoming, sender, conditions, _ = _incoming_like_query(receiver_id)
        result = await self._session.execute(
            select(func.count(incoming.id))
            .select_from(incoming)
            .join(sender, sender.id == incoming.sender_id)
            .join(Profile, Profile.user_id == incoming.sender_id)
            .where(*conditions)
        )
        return int(result.scalar_one())

    async def get_pending_incoming_like(
        self, receiver_id: int, like_id: int
    ) -> Like | None:
        incoming, _, _, base = _incoming_like_query(receiver_id)
        result = await self._session.execute(
            base.where(incoming.id == like_id).limit(1)
        )
        return result.scalar_one_or_none()
