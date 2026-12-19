"""Data access for user accounts."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import CampusOutfitVerification, User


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

    async def get_user_by_id(
        self, user_id: int, *, for_update: bool = False
    ) -> User | None:
        if not for_update:
            return await self._session.get(User, user_id)
        result = await self._session.execute(
            select(User).where(User.id == user_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def get_or_create_user(self, telegram_id: int) -> User:
        statement = (
            pg_insert(User)
            .values(
                telegram_id=telegram_id,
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

    async def list_campus_outfit_storage_keys(self, user_id: int) -> list[str]:
        result = await self._session.execute(
            select(CampusOutfitVerification.storage_key).where(
                CampusOutfitVerification.user_id == user_id,
                CampusOutfitVerification.storage_key.is_not(None),
            )
        )
        return [key for key in result.scalars().all() if key]

    async def delete_user(self, user_id: int) -> None:
        await self._session.execute(delete(User).where(User.id == user_id))
