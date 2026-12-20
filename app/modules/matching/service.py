"""Match listing, automatic contact reveal, detail, unmatch, and notification data."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.constants import AccountStatus, MatchStatus
from app.core.exceptions import (
    AccountInactive,
    MatchNotFound,
    UsernameRequired,
    UserNotFound,
    VerificationRequired,
)
from app.core.logging import get_logger
from app.database.models import Match, User
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.authentication.service import normalize_telegram_username
from app.modules.likes.repository import LikesRepository
from app.modules.matching.repository import MatchingRepository
from app.modules.matching.schemas import MatchNotification, MatchView
from app.modules.profiles.schemas import ProfileInfo
from app.modules.verification.repository import VerificationRepository

logger = get_logger(__name__)


async def _require_active_approved_user(session: AsyncSession, user_id: int) -> User:
    user = await AuthenticationRepository(session).get_user_by_id(user_id)
    if user is None:
        raise UserNotFound("Akun tidak ditemukan.")
    if user.account_status != AccountStatus.ACTIVE.value:
        raise AccountInactive("Akun kamu sedang tidak aktif.")
    if normalize_telegram_username(user.telegram_username) is None:
        raise UsernameRequired(
            "Username Telegram wajib diatur sebelum mengakses fitur TelMatch."
        )
    if not await VerificationRepository(session).is_approved(user_id):
        raise VerificationRequired("Akun kamu belum terverifikasi Campus Outfit.")
    return user


def _build_match_view(
    match: Match,
    viewer_id: int,
    other_user: User,
    profile: ProfileInfo,
    *,
    incoming_note: str | None = None,
) -> MatchView:
    active = match.status == MatchStatus.ACTIVE.value
    other_username: str | None = None
    chat_url: str | None = None
    if active:
        normalized = normalize_telegram_username(other_user.telegram_username)
        if normalized is not None:
            other_username = normalized
            chat_url = f"https://t.me/{other_username}"
    return MatchView(
        match_id=match.id,
        status=match.status,
        matched_at=match.matched_at,
        other_user_id=other_user.id,
        other_profile=profile,
        other_username=other_username,
        chat_url=chat_url,
        incoming_note=incoming_note if active else None,
    )


class MatchingService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def list_matches(self, user_id: int) -> list[MatchView]:
        async with self._session_factory() as session:
            await _require_active_approved_user(session, user_id)
            repo = MatchingRepository(session)
            likes_repo = LikesRepository(session)
            matches = await repo.list_active_for_user(user_id)
            views: list[MatchView] = []
            for match in matches:
                other_id = match.user_two_id if match.user_one_id == user_id else match.user_one_id
                found = await repo.get_user_and_profile(other_id)
                if found is None:
                    continue
                other_user, profile = found
                other_like = await likes_repo.get_like(other_id, user_id)
                views.append(
                    _build_match_view(
                        match,
                        user_id,
                        other_user,
                        ProfileInfo.from_profile(profile),
                        incoming_note=other_like.note if other_like is not None else None,
                    )
                )
            return views

    async def get_match_detail(self, user_id: int, match_id: int) -> MatchView:
        async with self._session_factory() as session:
            await _require_active_approved_user(session, user_id)
            repo = MatchingRepository(session)
            match = await repo.get_by_id(match_id)
            if match is None or user_id not in (match.user_one_id, match.user_two_id):
                raise MatchNotFound("Match tidak ditemukan.")
            other_id = match.user_two_id if match.user_one_id == user_id else match.user_one_id
            found = await repo.get_user_and_profile(other_id)
            if found is None:
                raise MatchNotFound("Profil match tidak ditemukan.")
            other_user, profile = found
            other_like = await LikesRepository(session).get_like(other_id, user_id)
            return _build_match_view(
                match,
                user_id,
                other_user,
                ProfileInfo.from_profile(profile),
                incoming_note=other_like.note if other_like is not None else None,
            )

    async def unmatch(self, user_id: int, match_id: int) -> bool:
        async with self._session_factory() as session:
            async with session.begin():
                await _require_active_approved_user(session, user_id)
                repo = MatchingRepository(session)
                match = await repo.get_by_id(match_id)
                if match is None or user_id not in (match.user_one_id, match.user_two_id):
                    raise MatchNotFound("Match tidak ditemukan.")
                if match.status != MatchStatus.ACTIVE.value:
                    return False
                match.status = MatchStatus.UNMATCHED.value
                match.updated_at = datetime.now(UTC)
                await session.flush()
                logger.info("match_unmatched", extra={"match_id": match_id, "user_id": user_id})
                return True

    async def get_notification_data(self, match_id: int) -> MatchNotification | None:
        async with self._session_factory() as session:
            repo = MatchingRepository(session)
            match = await repo.get_by_id(match_id)
            if match is None or match.status != MatchStatus.ACTIVE.value:
                return None
            first = await repo.get_user_and_profile(match.user_one_id)
            second = await repo.get_user_and_profile(match.user_two_id)
            if first is None or second is None:
                return None
            user_one, profile_one = first
            user_two, profile_two = second
            likes_repo = LikesRepository(session)
            one_to_two = await likes_repo.get_like(user_one.id, user_two.id)
            two_to_one = await likes_repo.get_like(user_two.id, user_one.id)
            return MatchNotification(
                match_id=match.id,
                user_one_telegram_id=user_one.telegram_id,
                user_one_profile=ProfileInfo.from_profile(profile_one),
                user_one_username=normalize_telegram_username(user_one.telegram_username),
                user_two_telegram_id=user_two.telegram_id,
                user_two_profile=ProfileInfo.from_profile(profile_two),
                user_two_username=normalize_telegram_username(user_two.telegram_username),
                note_for_user_one=two_to_one.note if two_to_one is not None else None,
                note_for_user_two=one_to_two.note if one_to_two is not None else None,
            )
