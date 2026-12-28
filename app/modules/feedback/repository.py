"""Data access for user feedback records."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Profile, User, UserFeedback


class FeedbackRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_feedback(self, feedback: UserFeedback) -> UserFeedback:
        self._session.add(feedback)
        await self._session.flush()
        return feedback

    async def count_feedback_since(self, user_id: int, since: datetime) -> int:
        stmt = (
            select(func.count())
            .select_from(UserFeedback)
            .where(
                UserFeedback.user_id == user_id,
                UserFeedback.created_at >= since,
            )
        )
        return int((await self._session.execute(stmt)).scalar_one())

    async def get_feedback_for_update(self, feedback_id: int) -> UserFeedback | None:
        stmt = (
            select(UserFeedback)
            .where(UserFeedback.id == feedback_id)
            .with_for_update()
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_feedback_detail(
        self, feedback_id: int
    ) -> tuple[UserFeedback, User, Profile | None] | None:
        stmt = (
            select(UserFeedback, User, Profile)
            .join(User, User.id == UserFeedback.user_id)
            .outerjoin(Profile, Profile.user_id == User.id)
            .where(UserFeedback.id == feedback_id)
        )
        row = (await self._session.execute(stmt)).first()
        if row is None:
            return None
        return row[0], row[1], row[2]

    async def list_feedback(
        self,
        status: str | None = None,
        *,
        limit: int,
        offset: int,
    ) -> list[tuple[UserFeedback, User, Profile | None]]:
        stmt = (
            select(UserFeedback, User, Profile)
            .join(User, User.id == UserFeedback.user_id)
            .outerjoin(Profile, Profile.user_id == User.id)
        )
        if status is not None:
            stmt = stmt.where(UserFeedback.status == status)
        stmt = stmt.order_by(UserFeedback.created_at.desc(), UserFeedback.id.desc())
        stmt = stmt.limit(limit).offset(offset)
        rows = (await self._session.execute(stmt)).all()
        return [(row[0], row[1], row[2]) for row in rows]

    async def count_feedback(self, status: str | None = None) -> int:
        stmt = select(func.count()).select_from(UserFeedback)
        if status is not None:
            stmt = stmt.where(UserFeedback.status == status)
        return int((await self._session.execute(stmt)).scalar_one())

    async def count_undelivered_feedback(self) -> int:
        stmt = (
            select(func.count())
            .select_from(UserFeedback)
            .where(UserFeedback.notification_delivered.is_(False))
        )
        return int((await self._session.execute(stmt)).scalar_one())
