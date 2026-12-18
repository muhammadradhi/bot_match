"""Candidate discovery queries."""

from __future__ import annotations

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import AccountStatus
from app.database.models import Block, Like, Pass, Profile, User


class DiscoveryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def next_candidate(self, viewer_id: int, preference: str) -> tuple[Profile, int] | None:
        liked = exists().where(Like.sender_id == viewer_id, Like.receiver_id == User.id)
        passed = exists().where(Pass.sender_id == viewer_id, Pass.receiver_id == User.id)
        viewer_blocked_candidate = exists().where(
            Block.blocker_id == viewer_id, Block.blocked_id == User.id
        )
        candidate_blocked_viewer = exists().where(
            Block.blocker_id == User.id, Block.blocked_id == viewer_id
        )
        statement = (
            select(Profile, User.id)
            .join(User, User.id == Profile.user_id)
            .where(
                User.id != viewer_id,
                User.email_verified.is_(True),
                User.account_status == AccountStatus.ACTIVE.value,
                User.discovery_enabled.is_(True),
                Profile.preference == preference,
                ~liked,
                ~passed,
                ~viewer_blocked_candidate,
                ~candidate_blocked_viewer,
            )
            .order_by(func.random())
            .limit(1)
        )
        result = await self._session.execute(statement)
        row = result.first()
        if row is None:
            return None
        profile, user_id = row
        return profile, user_id
