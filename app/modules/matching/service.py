"""Match listing, detail, unmatch, and notification data."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import MatchNotFound
from app.core.logging import get_logger
from app.modules.matching.repository import MatchingRepository
from app.modules.matching.schemas import MatchNotification, MatchView
from app.modules.profiles.schemas import ProfileInfo

logger = get_logger(__name__)


class MatchingService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def list_matches(self, user_id: int) -> list[MatchView]:
        async with self._session_factory() as session:
            repo = MatchingRepository(session)
            matches = await repo.list_active_for_user(user_id)
            views: list[MatchView] = []
            for match in matches:
                other_id = match.user_two_id if match.user_one_id == user_id else match.user_one_id
                found = await repo.get_other_profile(other_id)
                if found is None:
                    continue
                _, profile = found
                views.append(
                    MatchView(
                        match_id=match.id,
                        status=match.status,
                        matched_at=match.matched_at,
                        other_user_id=other_id,
                        other_profile=ProfileInfo.from_profile(profile),
                    )
                )
            return views

    async def get_match_detail(self, user_id: int, match_id: int) -> MatchView:
        async with self._session_factory() as session:
            repo = MatchingRepository(session)
            match = await repo.get_by_id(match_id)
            if match is None or user_id not in (match.user_one_id, match.user_two_id):
                raise MatchNotFound("Match tidak ditemukan.")
            other_id = match.user_two_id if match.user_one_id == user_id else match.user_one_id
            found = await repo.get_other_profile(other_id)
            if found is None:
                raise MatchNotFound("Profil match tidak ditemukan.")
            return MatchView(
                match_id=match.id,
                status=match.status,
                matched_at=match.matched_at,
                other_user_id=other_id,
                other_profile=ProfileInfo.from_profile(found[1]),
            )

    async def unmatch(self, user_id: int, match_id: int) -> bool:
        async with self._session_factory() as session:
            async with session.begin():
                repo = MatchingRepository(session)
                match = await repo.get_by_id(match_id)
                if match is None or user_id not in (match.user_one_id, match.user_two_id):
                    raise MatchNotFound("Match tidak ditemukan.")
                if match.status != "active":
                    return False
                match.status = "unmatched"
                match.updated_at = datetime.now(UTC)
                await session.flush()
                logger.info("match_unmatched", extra={"match_id": match_id, "user_id": user_id})
                return True

    async def get_notification_data(self, match_id: int) -> MatchNotification | None:
        async with self._session_factory() as session:
            repo = MatchingRepository(session)
            match = await repo.get_by_id(match_id)
            if match is None:
                return None
            first = await repo.get_user_and_profile(match.user_one_id)
            second = await repo.get_user_and_profile(match.user_two_id)
            if first is None or second is None:
                return None
            user_one, profile_one = first
            user_two, profile_two = second
            return MatchNotification(
                match_id=match.id,
                user_one_telegram_id=user_one.telegram_id,
                user_one_profile=ProfileInfo.from_profile(profile_one),
                user_two_telegram_id=user_two.telegram_id,
                user_two_profile=ProfileInfo.from_profile(profile_two),
            )
