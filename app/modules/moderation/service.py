"""Blocking and reporting workflows."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import AccountStatus
from app.core.exceptions import (
    AccountInactive,
    AlreadyReported,
    RateLimitExceeded,
    SelfInteraction,
    UserNotFound,
    ValidationError,
    VerificationRequired,
)
from app.core.logging import get_logger
from app.database.models import Report
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.matching.repository import MatchingRepository
from app.modules.moderation.repository import ModerationRepository
from app.modules.moderation.schemas import BlockedUserView, ReportInput
from app.modules.profiles.schemas import ProfileInfo
from app.modules.verification.repository import VerificationRepository

logger = get_logger(__name__)


def _first_error(exc: PydanticValidationError) -> str:
    errors = exc.errors()
    if errors:
        return str(errors[0].get("msg", "Data tidak valid."))
    return "Data tidak valid."


class ModerationService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def _require_actor(
        self, session: AsyncSession, user_id: int
    ) -> None:
        user = await AuthenticationRepository(session).get_user_by_id(user_id)
        if user is None:
            raise UserNotFound("Akun tidak ditemukan.")
        if user.account_status != AccountStatus.ACTIVE:
            raise AccountInactive("Akun kamu sedang tidak aktif.")
        if not await VerificationRepository(session).is_approved(user_id):
            raise VerificationRequired("Akun kamu belum terverifikasi Campus Outfit.")

    async def block_user(self, blocker_id: int, blocked_id: int) -> bool:
        if blocker_id == blocked_id:
            raise SelfInteraction("Kamu tidak dapat memblokir diri sendiri.")
        async with self._session_factory() as session:
            async with session.begin():
                await self._require_actor(session, blocker_id)
                blocked = await AuthenticationRepository(session).get_user_by_id(blocked_id)
                if blocked is None:
                    raise UserNotFound("Akun tujuan tidak ditemukan.")

                repo = ModerationRepository(session)
                inserted = await repo.add_block_if_absent(blocker_id, blocked_id)
                await MatchingRepository(session).unmatch_pair(
                    blocker_id, blocked_id, datetime.now(UTC)
                )
                logger.info(
                    "user_blocked",
                    extra={
                        "blocker_id": blocker_id,
                        "blocked_id": blocked_id,
                        "new_block": inserted,
                    },
                )
                return inserted

    async def list_blocked_users(
        self, user_id: int, *, limit: int, offset: int
    ) -> tuple[list[BlockedUserView], int]:
        async with self._session_factory() as session:
            await self._require_actor(session, user_id)
            repo = ModerationRepository(session)
            rows = await repo.list_blocks_for_blocker(
                user_id, limit=limit, offset=offset
            )
            total = await repo.count_blocks_for_blocker(user_id)
            views = [
                BlockedUserView(
                    user_id=block.blocked_id,
                    profile=ProfileInfo.from_profile(profile),
                    blocked_at=block.created_at,
                )
                for block, profile in rows
            ]
            return views, total

    async def get_blocked_user(
        self, user_id: int, blocked_user_id: int
    ) -> BlockedUserView | None:
        async with self._session_factory() as session:
            await self._require_actor(session, user_id)
            row = await ModerationRepository(session).get_block_for_blocker(
                user_id, blocked_user_id
            )
            if row is None:
                return None
            block, profile = row
            return BlockedUserView(
                user_id=block.blocked_id,
                profile=ProfileInfo.from_profile(profile),
                blocked_at=block.created_at,
            )

    async def unblock_user(self, blocker_id: int, blocked_id: int) -> bool:
        if blocker_id == blocked_id:
            raise SelfInteraction("Kamu tidak dapat membuka blokir diri sendiri.")
        async with self._session_factory() as session:
            async with session.begin():
                await self._require_actor(session, blocker_id)
                deleted = await ModerationRepository(session).delete_block(
                    blocker_id, blocked_id
                )
                logger.info(
                    "user_unblocked",
                    extra={
                        "blocker_id": blocker_id,
                        "blocked_id": blocked_id,
                        "removed": deleted,
                    },
                )
                return deleted

    async def report_user(
        self,
        reporter_id: int,
        reported_user_id: int,
        category: str,
        description: str | None = None,
    ) -> int:
        if reporter_id == reported_user_id:
            raise SelfInteraction("Kamu tidak dapat melaporkan diri sendiri.")
        try:
            validated = ReportInput(category=category, description=description)
        except PydanticValidationError as exc:
            raise ValidationError(_first_error(exc)) from exc

        async with self._session_factory() as session:
            async with session.begin():
                users_repo = AuthenticationRepository(session)
                reporter = await users_repo.get_user_by_id(reporter_id, for_update=True)
                if reporter is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                if reporter.account_status != AccountStatus.ACTIVE:
                    raise AccountInactive("Akun kamu sedang tidak aktif.")
                if not await VerificationRepository(session).is_approved(reporter_id):
                    raise VerificationRequired(
                        "Akun kamu belum terverifikasi Campus Outfit."
                    )
                reported = await users_repo.get_user_by_id(reported_user_id)
                if reported is None:
                    raise UserNotFound("Akun yang dilaporkan tidak ditemukan.")

                repo = ModerationRepository(session)
                if await repo.has_open_report(reporter_id, reported_user_id):
                    raise AlreadyReported("Laporan untuk akun ini masih dalam peninjauan.")
                since = datetime.now(UTC) - timedelta(hours=1)
                if await repo.count_reports_since(reporter_id, since) >= (
                    self._settings.report_max_per_hour
                ):
                    raise RateLimitExceeded("Terlalu banyak laporan dalam waktu singkat.")

                report = Report(
                    reporter_id=reporter_id,
                    reported_user_id=reported_user_id,
                    category=validated.category.value,
                    description=validated.description,
                    status="open",
                )
                try:
                    await repo.add_report(report)
                except IntegrityError as exc:
                    raise AlreadyReported(
                        "Laporan untuk akun ini masih dalam peninjauan."
                    ) from exc
                logger.info(
                    "user_reported",
                    extra={
                        "report_id": report.id,
                        "reporter_id": reporter_id,
                        "reported_user_id": reported_user_id,
                        "category": validated.category.value,
                    },
                )
                return report.id
