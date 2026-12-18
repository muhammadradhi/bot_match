"""Discovery workflow."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.constants import AccountStatus
from app.core.exceptions import AccountInactive, EmailNotVerified, ProfileIncomplete, UserNotFound
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.discovery.repository import DiscoveryRepository
from app.modules.discovery.schemas import CandidateView
from app.modules.profiles.repository import ProfileRepository


class DiscoveryService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def get_next_candidate(self, viewer_user_id: int) -> CandidateView | None:
        async with self._session_factory() as session:
            users_repo = AuthenticationRepository(session)
            viewer = await users_repo.get_user_by_id(viewer_user_id)
            if viewer is None:
                raise UserNotFound("Akun tidak ditemukan.")
            if viewer.account_status != AccountStatus.ACTIVE:
                raise AccountInactive("Akun kamu sedang tidak aktif.")
            if not viewer.email_verified:
                raise EmailNotVerified("Email belum terverifikasi.")

            profile = await ProfileRepository(session).get_by_user_id(viewer_user_id)
            if profile is None:
                raise ProfileIncomplete("Profil belum lengkap.")

            found = await DiscoveryRepository(session).next_candidate(
                viewer_user_id, profile.preference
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
