"""Administrative statistics, moderation actions, and audit queries."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import AccountStatus, ReportStatus
from app.core.exceptions import (
    AdminConflict,
    AdminRequired,
    UserNotFound,
    ValidationError,
)
from app.core.logging import get_logger
from app.database.models import Report
from app.modules.administration.repository import AdministrationRepository
from app.modules.administration.schemas import (
    AdminAuditView,
    AdminStats,
    AdminUserDetail,
    AdminUserSummary,
    ReportReviewResult,
    UserModerationHistoryItem,
    UserModerationResult,
)
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.moderation.repository import ModerationRepository
from app.modules.moderation.schemas import ReportView
from app.modules.profiles.repository import ProfileRepository
from app.modules.profiles.schemas import ProfileInfo
from app.modules.verification.repository import VerificationRepository
from app.modules.verification.schemas import (
    CampusOutfitDecisionResult,
    CampusOutfitReviewDetail,
    PendingCampusOutfitReview,
)

logger = get_logger(__name__)

ReviewAction = Literal["dismiss", "suspend", "ban"]
UserStatusAction = Literal["suspend", "ban", "restore"]

_REVIEW_ACTIONS = {"dismiss", "suspend", "ban"}
_REPORT_STATUSES = {status.value for status in ReportStatus}


def _report_view(
    row: tuple[Report, object, object, object, object],
) -> ReportView:
    report, reporter, reported, reporter_profile, reported_profile = row
    return ReportView(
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
        reviewed_at=report.reviewed_at,
    )


class AdministrationService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        verification_service=None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._verification_service = verification_service

    def _verifications(self):
        if self._verification_service is None:
            from app.integrations.storage.factory import build_private_storage
            from app.modules.verification.service import VerificationService

            self._verification_service = VerificationService(
                self._session_factory,
                self._settings,
                build_private_storage(self._settings),
            )
        return self._verification_service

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
                pending_verifications=await repo.count_pending_verifications(),
                active_users=await repo.count_users_by_status(
                    AccountStatus.ACTIVE.value
                ),
                approved_verifications=await repo.count_verifications_by_status(
                    "APPROVED"
                ),
                rejected_verifications=await repo.count_verifications_by_status(
                    "REJECTED"
                ),
                suspended_users=await repo.count_users_by_status(
                    AccountStatus.SUSPENDED.value
                ),
                banned_users=await repo.count_users_by_status(
                    AccountStatus.BANNED.value
                ),
            )

    async def list_reports(
        self, admin_telegram_id: int, status: str = "open", limit: int = 10, offset: int = 0
    ) -> list[ReportView]:
        self._require_admin(admin_telegram_id)
        if status not in _REPORT_STATUSES:
            raise ValidationError("Status laporan tidak dikenal.")
        async with self._session_factory() as session:
            rows = await ModerationRepository(session).list_reports_by_status(
                status, limit, offset
            )
            return [_report_view(row) for row in rows]

    async def list_open_reports(
        self, admin_telegram_id: int, limit: int = 10, offset: int = 0
    ) -> list[ReportView]:
        return await self.list_reports(
            admin_telegram_id, "open", limit=limit, offset=offset
        )

    async def count_reports(self, admin_telegram_id: int, status: str = "open") -> int:
        self._require_admin(admin_telegram_id)
        if status not in _REPORT_STATUSES:
            raise ValidationError("Status laporan tidak dikenal.")
        async with self._session_factory() as session:
            return await ModerationRepository(session).count_reports_by_status(status)

    async def get_report_detail(
        self, admin_telegram_id: int, report_id: int
    ) -> ReportView:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            row = await ModerationRepository(session).get_report_row(report_id)
        if row is None:
            raise ValidationError("Laporan tidak ditemukan.")
        return _report_view(row)

    async def review_report(
        self, admin_telegram_id: int, report_id: int, action: ReviewAction
    ) -> ReportReviewResult:
        self._require_admin(admin_telegram_id)
        if action not in _REVIEW_ACTIONS:
            raise ValidationError("Aksi moderasi tidak dikenal.")
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            async with session.begin():
                moderation_repo = ModerationRepository(session)
                report = await moderation_repo.get_report(report_id, for_update=True)
                if report is None or report.status != "open":
                    raise ValidationError("Laporan tidak ditemukan atau sudah ditinjau.")

                users_repo = AuthenticationRepository(session)
                admin_user = await users_repo.get_user_by_telegram_id(admin_telegram_id)
                if admin_user is not None and admin_user.id in (
                    report.reporter_id,
                    report.reported_user_id,
                ):
                    raise AdminConflict(
                        "Admin tidak dapat meninjau laporan yang melibatkan dirinya sendiri."
                    )

                reported_user = await users_repo.get_user_by_id(
                    report.reported_user_id, for_update=True
                )
                if reported_user is None:
                    report.status = "dismissed"
                    report.reviewed_at = now
                    await AdministrationRepository(session).add_audit_log(
                        admin_telegram_id=admin_telegram_id,
                        action="report.dismiss",
                        target_type="report",
                        target_id=report_id,
                        details={"reported_user_missing": True},
                    )
                    await session.flush()
                    logger.info(
                        "moderation_target_missing",
                        extra={
                            "admin_telegram_id": admin_telegram_id,
                            "report_id": report_id,
                        },
                    )
                    return ReportReviewResult(
                        report_id=report_id,
                        action=action,
                        report_status=report.status,
                        reported_user_id=None,
                        target_telegram_id=None,
                        account_status=None,
                    )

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
                await AdministrationRepository(session).add_audit_log(
                    admin_telegram_id=admin_telegram_id,
                    action=f"report.{action}",
                    target_type="report",
                    target_id=report_id,
                    details={
                        "reported_user_id": reported_user.id,
                        "category": report.category,
                        "report_status": report.status,
                        "account_status": reported_user.account_status,
                    },
                )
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
                return ReportReviewResult(
                    report_id=report_id,
                    action=action,
                    report_status=report.status,
                    reported_user_id=reported_user.id,
                    target_telegram_id=reported_user.telegram_id,
                    account_status=reported_user.account_status,
                )

    async def search_users(
        self, admin_telegram_id: int, query: str, limit: int = 20
    ) -> list[AdminUserSummary]:
        self._require_admin(admin_telegram_id)
        cleaned = query.strip()
        if not cleaned:
            raise ValidationError("Kata kunci pencarian wajib diisi.")
        if len(cleaned) > 100:
            raise ValidationError("Kata kunci pencarian maksimal 100 karakter.")
        numeric = cleaned.isdigit()
        if numeric:
            cleaned = str(int(cleaned))
        async with self._session_factory() as session:
            rows = await AdministrationRepository(session).search_users(
                cleaned, numeric=numeric, limit=limit
            )
            verification_repo = VerificationRepository(session)
            summaries: list[AdminUserSummary] = []
            for user, profile in rows:
                latest = await verification_repo.get_latest(user.id)
                summaries.append(
                    AdminUserSummary(
                        user_id=user.id,
                        telegram_id=user.telegram_id,
                        name=profile.name if profile else None,
                        account_status=user.account_status,
                        verification_status=latest.status if latest else None,
                        has_profile=profile is not None,
                    )
                )
            return summaries

    async def get_user_detail(
        self, admin_telegram_id: int, target_telegram_id: int
    ) -> AdminUserDetail:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            user = await AuthenticationRepository(session).get_user_by_telegram_id(
                target_telegram_id
            )
            if user is None:
                raise UserNotFound("Akun tidak ditemukan.")
            profile = await ProfileRepository(session).get_by_user_id(user.id)
            verification = await VerificationRepository(session).get_latest(user.id)
            reports = await ModerationRepository(session).list_reports_for_user(
                user.id, limit=10
            )
            history = tuple(
                UserModerationHistoryItem(
                    report_id=report.id,
                    role=(
                        "reported"
                        if report.reported_user_id == user.id
                        else "reporter"
                    ),
                    category=report.category,
                    status=report.status,
                    created_at=report.created_at,
                    reviewed_at=report.reviewed_at,
                )
                for report in reports
            )
            return AdminUserDetail(
                user_id=user.id,
                telegram_id=user.telegram_id,
                account_status=user.account_status,
                discovery_enabled=bool(user.discovery_enabled),
                created_at=user.created_at,
                verification_status=verification.status if verification else None,
                verification_submitted_at=(
                    verification.submitted_at if verification else None
                ),
                verification_decided_at=(
                    verification.decided_at if verification else None
                ),
                verification_rejection_reason=(
                    verification.rejection_reason if verification else None
                ),
                profile=ProfileInfo.from_profile(profile) if profile else None,
                moderation_history=history,
            )

    async def _change_user_status(
        self, admin_telegram_id: int, target_telegram_id: int, action: UserStatusAction
    ) -> UserModerationResult:
        self._require_admin(admin_telegram_id)
        if action not in {"suspend", "ban", "restore"}:
            raise ValidationError("Aksi status akun tidak dikenal.")
        if target_telegram_id == admin_telegram_id:
            if action == "restore":
                raise AdminConflict("Admin tidak dapat memulihkan akunnya sendiri.")
            raise AdminConflict("Admin tidak dapat memoderasi akunnya sendiri.")
        new_status = {
            "suspend": AccountStatus.SUSPENDED.value,
            "ban": AccountStatus.BANNED.value,
            "restore": AccountStatus.ACTIVE.value,
        }[action]
        async with self._session_factory() as session:
            async with session.begin():
                users_repo = AuthenticationRepository(session)
                user = await users_repo.get_user_by_telegram_id(
                    target_telegram_id, for_update=True
                )
                if user is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                previous = user.account_status
                if action == "suspend":
                    if previous == AccountStatus.SUSPENDED.value:
                        raise ValidationError("Akun sudah ditangguhkan.")
                    if previous == AccountStatus.BANNED.value:
                        raise ValidationError("Akun sudah dibanned.")
                elif action == "ban":
                    if previous == AccountStatus.BANNED.value:
                        raise ValidationError("Akun sudah dibanned.")
                elif previous == AccountStatus.ACTIVE.value:
                    raise ValidationError("Akun sudah aktif.")
                user.account_status = new_status
                await AdministrationRepository(session).add_audit_log(
                    admin_telegram_id=admin_telegram_id,
                    action=f"user.{action}",
                    target_type="user",
                    target_id=target_telegram_id,
                    details={
                        "user_id": user.id,
                        "previous_status": previous,
                        "account_status": new_status,
                    },
                )
                await session.flush()
                logger.info(
                    "account_status_changed",
                    extra={
                        "admin_telegram_id": admin_telegram_id,
                        "user_id": user.id,
                        "action": action,
                        "previous_status": previous,
                        "account_status": new_status,
                    },
                )
                return UserModerationResult(
                    user_id=user.id,
                    telegram_id=user.telegram_id,
                    previous_status=previous,
                    account_status=new_status,
                )

    async def suspend_user(
        self, admin_telegram_id: int, target_telegram_id: int
    ) -> UserModerationResult:
        return await self._change_user_status(
            admin_telegram_id, target_telegram_id, "suspend"
        )

    async def ban_user(
        self, admin_telegram_id: int, target_telegram_id: int
    ) -> UserModerationResult:
        return await self._change_user_status(
            admin_telegram_id, target_telegram_id, "ban"
        )

    async def restore_user(
        self, admin_telegram_id: int, target_telegram_id: int
    ) -> UserModerationResult:
        return await self._change_user_status(
            admin_telegram_id, target_telegram_id, "restore"
        )

    async def _record_audit_after_commit(
        self,
        *,
        admin_telegram_id: int,
        action: str,
        target_type: str,
        target_id: int | None,
        details: dict[str, object],
    ) -> None:
        try:
            async with self._session_factory() as session:
                async with session.begin():
                    await AdministrationRepository(session).add_audit_log(
                        admin_telegram_id=admin_telegram_id,
                        action=action,
                        target_type=target_type,
                        target_id=target_id,
                        details=details,
                    )
        except Exception:  # noqa: BLE001 - committed action must not be reported failed
            logger.exception(
                "admin_audit_record_failed",
                extra={
                    "admin_telegram_id": admin_telegram_id,
                    "action": action,
                },
            )

    async def list_pending_campus_outfit(
        self, admin_telegram_id: int, limit: int = 20, offset: int = 0
    ) -> list[PendingCampusOutfitReview]:
        """Backend entry point for the Phase 2 Admin Bot."""
        return await self._verifications().list_pending_for_review(
            admin_telegram_id, limit, offset
        )

    async def count_pending_campus_outfit(self, admin_telegram_id: int) -> int:
        return await self._verifications().count_pending_for_review(admin_telegram_id)

    async def get_campus_outfit_detail(
        self, admin_telegram_id: int, verification_id: int
    ) -> CampusOutfitReviewDetail:
        return await self._verifications().get_review_detail(
            admin_telegram_id, verification_id
        )

    async def load_campus_outfit_evidence(
        self, admin_telegram_id: int, verification_id: int
    ) -> bytes:
        return await self._verifications().load_evidence(
            admin_telegram_id, verification_id
        )

    async def decide_campus_outfit(
        self,
        admin_telegram_id: int,
        verification_id: int,
        *,
        approve: bool,
        reason: str | None = None,
    ) -> CampusOutfitDecisionResult:
        """Approve or reject a Campus Outfit submission. Used by the Admin Bot."""
        result = await self._verifications().decide(
            verification_id,
            admin_telegram_id,
            approve=approve,
            reason=reason,
        )
        await self._record_audit_after_commit(
            admin_telegram_id=admin_telegram_id,
            action=(
                "campus_outfit.approve" if approve else "campus_outfit.reject"
            ),
            target_type="campus_outfit_verification",
            target_id=verification_id,
            details={
                "user_id": result.user_id,
                "telegram_id": result.telegram_id,
                "status": result.status,
                "evidence_deleted": result.evidence_deleted,
            },
        )
        return result

    async def list_recent_activity(
        self, admin_telegram_id: int, limit: int = 10, offset: int = 0
    ) -> list[AdminAuditView]:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            rows = await AdministrationRepository(session).list_audit_logs(
                limit, offset
            )
            return [
                AdminAuditView(
                    id=row.id,
                    admin_telegram_id=row.admin_telegram_id,
                    action=row.action,
                    target_type=row.target_type,
                    target_id=row.target_id,
                    details=dict(row.details or {}),
                    created_at=row.created_at,
                )
                for row in rows
            ]

    async def count_recent_activity(self, admin_telegram_id: int) -> int:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            return await AdministrationRepository(session).count_audit_logs()
