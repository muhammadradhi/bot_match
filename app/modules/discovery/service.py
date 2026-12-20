"""Discovery workflow and persistent partner filters."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import AccountStatus
from app.core.exceptions import (
    AccountInactive,
    ProfileIncomplete,
    UsernameRequired,
    UserNotFound,
    VerificationRequired,
)
from app.core.logging import get_logger
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.authentication.service import normalize_telegram_username
from app.modules.discovery.filters import (
    DiscoveryFilterView,
    effective_filters,
    validate_academic_years,
    validate_faculties,
    validate_genders,
    validate_preferences,
    view_from_row,
)
from app.modules.discovery.repository import DiscoveryRepository
from app.modules.discovery.schemas import CandidateView
from app.modules.profiles.repository import ProfileRepository
from app.modules.verification.repository import VerificationRepository

logger = get_logger(__name__)

_UNSET: object = object()


@dataclass(frozen=True)
class _ViewerContext:
    user_id: int
    preference: str | None


class DiscoveryService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def _viewer_context(self, session: AsyncSession, viewer_user_id: int) -> _ViewerContext:
        users_repo = AuthenticationRepository(session)
        viewer = await users_repo.get_user_by_id(viewer_user_id)
        if viewer is None:
            raise UserNotFound("Akun tidak ditemukan.")
        if viewer.account_status != AccountStatus.ACTIVE:
            raise AccountInactive("Akun kamu sedang tidak aktif.")
        if normalize_telegram_username(viewer.telegram_username) is None:
            raise UsernameRequired(
                "Username Telegram wajib diatur sebelum mengakses discovery."
            )
        if not await VerificationRepository(session).is_approved(viewer_user_id):
            raise VerificationRequired("Akun kamu belum terverifikasi Campus Outfit.")
        profile = await ProfileRepository(session).get_by_user_id(viewer_user_id)
        return _ViewerContext(
            user_id=viewer.id,
            preference=profile.preference if profile is not None else None,
        )

    async def get_next_candidate(self, viewer_user_id: int) -> CandidateView | None:
        async with self._session_factory() as session:
            context = await self._viewer_context(session, viewer_user_id)
            if context.preference is None:
                raise ProfileIncomplete("Profil belum lengkap.")

            repo = DiscoveryRepository(session)
            row = await repo.get_filter(viewer_user_id)
            effective = effective_filters(row, context.preference)
            found = await repo.next_candidate(
                viewer_user_id,
                faculties=effective.faculties,
                academic_years=effective.academic_years,
                genders=effective.genders,
                preferences=effective.preferences,
            )
            if found is None:
                return None
            candidate_profile, candidate_user_id = found
            return CandidateView(
                user_id=candidate_user_id,
                photo_file_id=candidate_profile.photo_file_id,
                gender=candidate_profile.gender,
                name=candidate_profile.name,
                academic_year=candidate_profile.academic_year,
                faculty=candidate_profile.faculty,
                description=candidate_profile.description,
                preference=candidate_profile.preference,
            )

    async def get_filters(self, user_id: int) -> DiscoveryFilterView:
        async with self._session_factory() as session:
            context = await self._viewer_context(session, user_id)
            row = await DiscoveryRepository(session).get_filter(user_id)
            return view_from_row(row, context.preference)

    async def update_filters(
        self,
        user_id: int,
        *,
        faculties: list[str] | object = _UNSET,
        academic_years: list[int] | object = _UNSET,
        genders: list[str] | object = _UNSET,
        preferences: list[str] | object = _UNSET,
    ) -> DiscoveryFilterView:
        if self._settings is None:
            raise RuntimeError("DiscoveryService requires settings to validate filters")
        async with self._session_factory() as session:
            async with session.begin():
                context = await self._viewer_context(session, user_id)
                repo = DiscoveryRepository(session)
                existing = await repo.get_filter(user_id)
                if existing is None:
                    current_faculties: list[str] = []
                    current_years: list[int] = []
                    current_genders: list[str] = []
                    current_preferences: list[str] = (
                        [context.preference] if context.preference else []
                    )
                else:
                    current_faculties = list(existing.faculties or [])
                    current_years = [int(item) for item in (existing.academic_years or [])]
                    current_genders = list(existing.genders or [])
                    current_preferences = list(existing.preferences or [])

                if faculties is not _UNSET:
                    current_faculties = validate_faculties(
                        list(faculties),  # type: ignore[arg-type]
                        self._settings.faculties,
                    )
                if academic_years is not _UNSET:
                    current_years = validate_academic_years(
                        list(academic_years),  # type: ignore[arg-type]
                        self._settings.valid_academic_years(),
                    )
                if genders is not _UNSET:
                    current_genders = validate_genders(list(genders))  # type: ignore[arg-type]
                if preferences is not _UNSET:
                    current_preferences = validate_preferences(
                        list(preferences)  # type: ignore[arg-type]
                    )

                row = await repo.upsert_filter(
                    user_id,
                    faculties=current_faculties,
                    academic_years=current_years,
                    genders=current_genders,
                    preferences=current_preferences,
                )
                logger.info("discovery_filters_updated", extra={"user_id": user_id})
                return view_from_row(row, context.preference)

    update_filter = update_filters

    async def reset_filters(self, user_id: int) -> DiscoveryFilterView:
        async with self._session_factory() as session:
            async with session.begin():
                context = await self._viewer_context(session, user_id)
                await DiscoveryRepository(session).reset_filter(user_id)
                logger.info("discovery_filters_reset", extra={"user_id": user_id})
                return view_from_row(None, context.preference)

    reset_filter = reset_filters
