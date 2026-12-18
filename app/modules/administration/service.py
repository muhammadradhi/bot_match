"""Administrative statistics and moderation actions."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import AccountStatus
from app.core.exceptions import AdminRequired, UserNotFound, ValidationError
from app.core.logging import get_logger
from app.modules.administration.repository import AdministrationRepository
from app.modules.administration.schemas import AdminStats
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.moderation.repository import ModerationRepository
from app.modules.moderation.schemas import ReportView

logger = get_logger(__name__)

ReviewAction = Literal["dismiss", "suspend", "ban"]


class AdministrationService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    def _require_admin(self, admin_telegram_id: int) -> None:
        if not self._settings.is_admin(admin_telegram_id):
            raise AdminRequired("Fitur ini hanya untuk admin.")

    async def get_stats(self, admin_telegram_id: int) -> AdminStats:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            repo = AdministrationRepository(session)
            return AdminStats(
                total_users=await repo.count_users(),
                verified_users=await repo.count_verified_users(),
                profiles=await repo.count_profiles(),
                active_matches=await repo.count_active_matches(),
                open_reports=await repo.count_open_reports(),
            )

    async def list_open_reports(self, admin_telegram_id: int, limit: int = 10) -> list[ReportView]:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            rows = await ModerationRepository(session).list_reports_by_status("open", limit)
            return [
                ReportView(
                    report_id=report.id,
                    category=report.category,
                    description=report.description,
                    status=report.status,
                    created_at=report.created_at,
                    reporter_user_id=reporter.id,
                    reporter_name=reporter_profile.name if reporter_profile else None,
                    reported_user_id=reported.id,
                    reported_telegram_id=reported.telegram_id,
                    reported_name=reported_profile.name if reported_profile else None,
                    reported_account_status=reported.account_status,
                )
                for report, reporter, reported, reporter_profile, reported_profile in rows
            ]

    async def review_report(
        self, admin_telegram_id: int, report_id: int, action: ReviewAction
    ) -> None:
        self._require_admin(admin_telegram_id)
        if action not in ("dismiss", "suspend", "ban"):
            raise ValidationError("Aksi moderasi tidak dikenal.")
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            async with session.begin():
                moderation_repo = ModerationRepository(session)
                report = await moderation_repo.get_report(report_id)
                if report is None or report.status != "open":
                    raise ValidationError("Laporan tidak ditemukan atau sudah ditinjau.")

                users_repo = AuthenticationRepository(session)
                reported_user = await users_repo.get_user_by_id(report.reported_user_id)
                if reported_user is None:
                    report.status = "dismissed"
                    report.reviewed_at = now
                    await session.flush()
                    logger.info(
                        "moderation_target_missing",
                        extra={
                            "admin_telegram_id": admin_telegram_id,
                            "report_id": report_id,
                        },
                    )
                    return

                if action == "dismiss":
                    report.status = "dismissed"
                else:
                    report.status = "actioned"
                    reported_user.account_status = (
                        AccountStatus.SUSPENDED.value
                        if action == "suspend"
                        else AccountStatus.BANNED.value
                    )
                report.reviewed_at = now
                await session.flush()
                logger.info(
                    "moderation_action",
                    extra={
                        "admin_telegram_id": admin_telegram_id,
                        "report_id": report_id,
                        "action": action,
                        "reported_user_id": reported_user.id,
                        "account_status": reported_user.account_status,
                    },
                )

    async def restore_user(self, admin_telegram_id: int, target_telegram_id: int) -> None:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            async with session.begin():
                users_repo = AuthenticationRepository(session)
                user = await users_repo.get_user_by_telegram_id(target_telegram_id)
                if user is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                previous = user.account_status
                user.account_status = AccountStatus.ACTIVE.value
                await session.flush()
                logger.info(
                    "account_restored",
                    extra={
                        "admin_telegram_id": admin_telegram_id,
                        "user_id": user.id,
                        "previous_status": previous,
                    },
                )
