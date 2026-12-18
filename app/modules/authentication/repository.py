"""Data access for users and email verifications."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import EmailVerification, User


class AuthenticationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_user_by_telegram_id(
        self, telegram_id: int, *, for_update: bool = False
    ) -> User | None:
        statement = select(User).where(User.telegram_id == telegram_id)
        if for_update:
            statement = statement.with_for_update()
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def get_user_by_id(self, user_id: int) -> User | None:
        return await self._session.get(User, user_id)

    async def get_user_by_email(self, email: str) -> User | None:
        result = await self._session.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def get_or_create_user(self, telegram_id: int) -> User:
        statement = (
            pg_insert(User)
            .values(
                telegram_id=telegram_id,
                email_verified=False,
                account_status="active",
                discovery_enabled=True,
            )
            .on_conflict_do_nothing(index_elements=["telegram_id"])
        )
        await self._session.execute(statement)
        await self._session.flush()
        user = await self.get_user_by_telegram_id(telegram_id)
        assert user is not None
        return user

    async def add_verification(self, verification: EmailVerification) -> EmailVerification:
        self._session.add(verification)
        await self._session.flush()
        return verification

    async def count_verifications_since(self, user_id: int, since: datetime) -> int:
        result = await self._session.execute(
            select(func.count(EmailVerification.id)).where(
                EmailVerification.user_id == user_id,
                EmailVerification.created_at >= since,
            )
        )
        return int(result.scalar_one())

    async def get_latest_verification(self, user_id: int) -> EmailVerification | None:
        result = await self._session.execute(
            select(EmailVerification)
            .where(EmailVerification.user_id == user_id)
            .order_by(EmailVerification.created_at.desc(), EmailVerification.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_latest_active_verification(self, user_id: int) -> EmailVerification | None:
        result = await self._session.execute(
            select(EmailVerification)
            .where(
                EmailVerification.user_id == user_id,
                EmailVerification.consumed_at.is_(None),
            )
            .order_by(EmailVerification.created_at.desc(), EmailVerification.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def invalidate_active_verifications(
        self, user_id: int, at: datetime, *, exclude_id: int | None = None
    ) -> None:
        statement = (
            update(EmailVerification)
            .where(
                EmailVerification.user_id == user_id,
                EmailVerification.consumed_at.is_(None),
            )
            .values(consumed_at=at)
        )
        if exclude_id is not None:
            statement = statement.where(EmailVerification.id != exclude_id)
        await self._session.execute(statement)

    async def delete_user(self, user_id: int) -> None:
        await self._session.execute(delete(User).where(User.id == user_id))
