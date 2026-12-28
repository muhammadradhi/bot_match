"""Application service for user feedback (Hubungi Admin)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import AccountStatus, FeedbackStatus
from app.core.exceptions import (
    AccountInactive,
    AdminRequired,
    FeedbackNotFound,
    RateLimitExceeded,
    UserNotFound,
    ValidationError,
)
from app.core.logging import get_logger
from app.database.models import AdminAuditLog, Profile, User, UserFeedback
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.feedback.repository import FeedbackRepository
from app.modules.feedback.schemas import FeedbackInput, FeedbackView

logger = get_logger(__name__)

_VALID_STATUSES = {status.value for status in FeedbackStatus}
_ADMIN_ALLOWED_TRANSITIONS = {
    FeedbackStatus.REVIEWED.value,
    FeedbackStatus.RESOLVED.value,
}


def _first_error(exc: PydanticValidationError) -> str:
    errors = exc.errors()
    if errors:
        return str(errors[0].get("msg", "Data tidak valid."))
    return "Data tidak valid."


def _to_view(feedback: UserFeedback, user: User, profile: Profile | None) -> FeedbackView:
    return FeedbackView(
        feedback_id=feedback.id,
        user_id=feedback.user_id,
        user_telegram_id=user.telegram_id,
        user_telegram_username=user.telegram_username,
        user_display_name=profile.name if profile is not None else None,
        category=feedback.category,
        message=feedback.message,
        status=feedback.status,
        notification_delivered=feedback.notification_delivered,
        notification_error=feedback.notification_error,
        reviewed_by_admin_telegram_id=feedback.reviewed_by_admin_telegram_id,
        reviewed_at=feedback.reviewed_at,
        resolved_at=feedback.resolved_at,
        created_at=feedback.created_at,
        updated_at=feedback.updated_at,
    )


class FeedbackService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    def _require_admin(self, admin_telegram_id: int) -> None:
        if not self._settings.is_admin(admin_telegram_id):
            raise AdminRequired("Kamu tidak memiliki akses admin.")

    async def submit_feedback(
        self,
        user_id: int,
        category: str,
        message: str,
    ) -> FeedbackView:
        """Persist a new user feedback submission with validation and rate limiting."""
        try:
            validated = FeedbackInput(category=category, message=message)
        except PydanticValidationError as exc:
            raise ValidationError(_first_error(exc)) from exc

        async with self._session_factory() as session:
            async with session.begin():
                users_repo = AuthenticationRepository(session)
                user = await users_repo.get_user_by_id(user_id, for_update=True)
                if user is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                if user.account_status != AccountStatus.ACTIVE:
                    raise AccountInactive("Akun kamu sedang tidak aktif.")

                repo = FeedbackRepository(session)
                since = datetime.now(UTC) - timedelta(hours=1)
                if await repo.count_feedback_since(user_id, since) >= (
                    self._settings.feedback_max_per_hour
                ):
                    raise RateLimitExceeded(
                        "Kamu sudah mengirim terlalu banyak laporan dalam waktu singkat. "
                        "Silakan coba lagi nanti."
                    )

                feedback = UserFeedback(
                    user_id=user_id,
                    category=validated.category.value,
                    message=validated.message,
                    status=FeedbackStatus.PENDING.value,
                    notification_delivered=False,
                )
                await repo.add_feedback(feedback)
                detail = await repo.get_feedback_detail(feedback.id)
                assert detail is not None
                view = _to_view(*detail)
                logger.info(
                    "user_feedback_created",
                    extra={
                        "feedback_id": feedback.id,
                        "user_id": user_id,
                        "category": validated.category.value,
                    },
                )
                return view

    async def record_notification_result(
        self,
        feedback_id: int,
        *,
        delivered: bool,
        error_type: str | None = None,
    ) -> None:
        """Persist Admin Bot notification delivery outcome without affecting the feedback row."""
        safe_error = error_type[:128] if error_type else None
        async with self._session_factory() as session:
            async with session.begin():
                feedback = await FeedbackRepository(session).get_feedback_for_update(feedback_id)
                if feedback is None:
                    return
                feedback.notification_delivered = delivered
                feedback.notification_error = None if delivered else safe_error
                feedback.updated_at = datetime.now(UTC)

    async def list_feedback(
        self,
        admin_telegram_id: int,
        status: str | None = None,
        *,
        limit: int = 5,
        offset: int = 0,
    ) -> list[FeedbackView]:
        self._require_admin(admin_telegram_id)
        if status is not None and status not in _VALID_STATUSES:
            raise ValidationError("Status feedback tidak valid.")
        async with self._session_factory() as session:
            rows = await FeedbackRepository(session).list_feedback(
                status, limit=limit, offset=offset
            )
            return [_to_view(*row) for row in rows]

    async def count_feedback(
        self,
        admin_telegram_id: int,
        status: str | None = None,
    ) -> int:
        self._require_admin(admin_telegram_id)
        if status is not None and status not in _VALID_STATUSES:
            raise ValidationError("Status feedback tidak valid.")
        async with self._session_factory() as session:
            return await FeedbackRepository(session).count_feedback(status)

    async def count_undelivered(self, admin_telegram_id: int) -> int:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            return await FeedbackRepository(session).count_undelivered_feedback()

    async def get_feedback_detail(
        self,
        admin_telegram_id: int,
        feedback_id: int,
    ) -> FeedbackView:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            row = await FeedbackRepository(session).get_feedback_detail(feedback_id)
            if row is None:
                raise FeedbackNotFound("Laporan feedback tidak ditemukan.")
            return _to_view(*row)

    async def update_feedback_status(
        self,
        admin_telegram_id: int,
        feedback_id: int,
        new_status: str,
    ) -> FeedbackView:
        self._require_admin(admin_telegram_id)
        if new_status not in _ADMIN_ALLOWED_TRANSITIONS:
            raise ValidationError("Status tujuan tidak valid.")
        async with self._session_factory() as session:
            async with session.begin():
                repo = FeedbackRepository(session)
                feedback = await repo.get_feedback_for_update(feedback_id)
                if feedback is None:
                    raise FeedbackNotFound("Laporan feedback tidak ditemukan.")

                now = datetime.now(UTC)
                previous_status = feedback.status
                feedback.status = new_status
                feedback.reviewed_by_admin_telegram_id = admin_telegram_id
                if feedback.reviewed_at is None:
                    feedback.reviewed_at = now
                if new_status == FeedbackStatus.RESOLVED.value:
                    feedback.resolved_at = now
                feedback.updated_at = now

                if previous_status != new_status:
                    session.add(
                        AdminAuditLog(
                            admin_telegram_id=admin_telegram_id,
                            action=f"feedback.{new_status}",
                            target_type="user_feedback",
                            target_id=feedback.id,
                            details={
                                "previous_status": previous_status,
                                "new_status": new_status,
                                "category": feedback.category,
                            },
                        )
                    )
                await session.flush()
                detail = await repo.get_feedback_detail(feedback.id)
                assert detail is not None
                view = _to_view(*detail)
                logger.info(
                    "user_feedback_status_updated",
                    extra={
                        "feedback_id": feedback.id,
                        "admin_telegram_id": admin_telegram_id,
                        "previous_status": previous_status,
                        "new_status": new_status,
                    },
                )
                return view
