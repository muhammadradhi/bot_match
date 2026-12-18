"""Blocking and reporting workflows."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import AccountStatus
from app.core.exceptions import (
    AccountInactive,
    AlreadyReported,
    EmailNotVerified,
    RateLimitExceeded,
    SelfInteraction,
    UserNotFound,
    ValidationError,
)
from app.core.logging import get_logger
from app.database.models import Report
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.matching.repository import MatchingRepository
from app.modules.moderation.repository import ModerationRepository
from app.modules.moderation.schemas import ReportInput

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

    async def block_user(self, blocker_id: int, blocked_id: int) -> bool:
        if blocker_id == blocked_id:
            raise SelfInteraction("Kamu tidak dapat memblokir diri sendiri.")
        async with self._session_factory() as session:
            async with session.begin():
                users_repo = AuthenticationRepository(session)
                blocker = await users_repo.get_user_by_id(blocker_id)
                if blocker is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                if blocker.account_status != AccountStatus.ACTIVE:
                    raise AccountInactive("Akun kamu sedang tidak aktif.")
                blocked = await users_repo.get_user_by_id(blocked_id)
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
                reporter = await users_repo.get_user_by_id(reporter_id)
                if reporter is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                if reporter.account_status != AccountStatus.ACTIVE:
                    raise AccountInactive("Akun kamu sedang tidak aktif.")
                if not reporter.email_verified:
                    raise EmailNotVerified("Email belum terverifikasi.")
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
                await repo.add_report(report)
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
