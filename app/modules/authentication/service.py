"""Account lifecycle workflows (no email/OTP registration)."""

from __future__ import annotations

import re

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.constants import AccountStatus
from app.core.exceptions import (
    AccountInactive,
    UserNotFound,
    VerificationRequired,
    VerificationStorageError,
)
from app.core.logging import get_logger
from app.database.models import User
from app.integrations.storage.base import PrivateStorage
from app.modules.authentication.repository import AuthenticationRepository

logger = get_logger(__name__)

_TELEGRAM_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{5,32}$")


def normalize_telegram_username(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().lstrip("@").lower()
    if not cleaned or not _TELEGRAM_USERNAME_PATTERN.fullmatch(cleaned):
        return None
    return cleaned


class AuthenticationService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        storage: PrivateStorage | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._storage = storage

    async def get_or_create_user(self, telegram_id: int) -> User:
        async with self._session_factory() as session:
            async with session.begin():
                repo = AuthenticationRepository(session)
                return await repo.get_or_create_user(telegram_id)

    async def get_user_by_telegram_id(self, telegram_id: int) -> User | None:
        async with self._session_factory() as session:
            repo = AuthenticationRepository(session)
            return await repo.get_user_by_telegram_id(telegram_id)

    async def get_user_by_id(self, user_id: int) -> User | None:
        async with self._session_factory() as session:
            repo = AuthenticationRepository(session)
            return await repo.get_user_by_id(user_id)

    async def update_telegram_username(
        self, telegram_id: int, username: str | None
    ) -> User | None:
        normalized = normalize_telegram_username(username)
        async with self._session_factory() as session:
            async with session.begin():
                repo = AuthenticationRepository(session)
                user = await repo.get_user_by_telegram_id(telegram_id)
                if user is None:
                    return None
                if user.telegram_username != normalized:
                    user.telegram_username = normalized
                    await session.flush()
                    logger.info("telegram_username_updated", extra={"user_id": user.id})
                return user

    async def require_active_user(self, user_id: int) -> User:
        async with self._session_factory() as session:
            repo = AuthenticationRepository(session)
            user = await repo.get_user_by_id(user_id)
        if user is None:
            raise UserNotFound("Akun tidak ditemukan.")
        if user.account_status != AccountStatus.ACTIVE:
            raise AccountInactive("Akun kamu sedang tidak aktif.")
        return user

    async def require_verified_user(self, telegram_id: int) -> User:
        """Backward-compatible helper requiring an APPROVED account."""
        from app.modules.verification.repository import VerificationRepository

        async with self._session_factory() as session:
            repo = AuthenticationRepository(session)
            user = await repo.get_user_by_telegram_id(telegram_id)
            if user is None:
                raise UserNotFound("Akun tidak ditemukan.")
            if user.account_status != AccountStatus.ACTIVE:
                raise AccountInactive("Akun kamu sedang tidak aktif.")
            if not await VerificationRepository(session).is_approved(user.id):
                raise VerificationRequired(
                    "Akun kamu belum terverifikasi Campus Outfit."
                )
        return user

    async def delete_account(self, telegram_id: int) -> None:
        user_id: int
        keys: list[str]
        async with self._session_factory() as session:
            async with session.begin():
                repo = AuthenticationRepository(session)
                user = await repo.get_user_by_telegram_id(telegram_id, for_update=True)
                if user is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                user_id = user.id
                keys = await repo.list_campus_outfit_storage_keys(user_id)
                if keys and self._storage is None:
                    raise VerificationStorageError(
                        "Bukti Campus Outfit tidak dapat dihapus karena storage tidak "
                        "tersedia. Coba lagi sebelum menghapus akun."
                    )
                assert self._storage is not None or not keys
                # Evidence must be handled before the user row (and cascaded
                # verification rows) are removed. If deletion or commit fails,
                # the transaction rolls back and storage keys remain for retry.
                for key in keys:
                    assert self._storage is not None
                    try:
                        deleted = await self._storage.delete(key)
                    except Exception:  # noqa: BLE001 - storage boundary
                        deleted = False
                    if not deleted:
                        raise VerificationStorageError(
                            "Bukti Campus Outfit gagal dihapus. Coba lagi sebelum "
                            "menghapus akun."
                        )
                await repo.delete_user(user_id)
        logger.info("account_deleted", extra={"user_id": user_id})
