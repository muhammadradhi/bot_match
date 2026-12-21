"""Like and pass workflows with mutual-match creation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import LOVE_NOTE_MAX_LENGTH, AccountStatus, MatchStatus
from app.core.exceptions import (
    AccountInactive,
    DiscoveryDisabled,
    ProfileIncomplete,
    RateLimitExceeded,
    SelfInteraction,
    UserBlocked,
    UsernameRequired,
    UserNotFound,
    ValidationError,
    VerificationRequired,
)
from app.core.logging import get_logger
from app.database.models import Profile, User
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.authentication.service import normalize_telegram_username
from app.modules.discovery.repository import DiscoveryRepository
from app.modules.likes.repository import LikesRepository
from app.modules.matching.repository import MatchingRepository
from app.modules.profiles.repository import ProfileRepository
from app.modules.verification.repository import VerificationRepository

logger = get_logger(__name__)


@dataclass(frozen=True)
class LikeResult:
    liked: bool
    already_liked: bool
    match_created: bool
    match_id: int | None
    match_status: str | None
    like_id: int | None = None
    receiver_telegram_id: int | None = None
    new_like: bool = False


@dataclass(frozen=True)
class IncomingLikeView:
    like_id: int
    sender_user_id: int
    created_at: datetime


class LikesService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def _validate_active_participant(
        self, session: AsyncSession, user_id: int, *, require_discoverable: bool
    ) -> tuple[User, Profile]:
        user = await AuthenticationRepository(session).get_user_by_id(user_id)
        if user is None:
            raise UserNotFound("Akun tidak ditemukan.")
        if user.account_status != AccountStatus.ACTIVE:
            raise AccountInactive("Akun sedang tidak aktif.")
        if normalize_telegram_username(user.telegram_username) is None:
            raise UsernameRequired(
                "Username Telegram wajib diatur sebelum melanjutkan."
            )
        if not await VerificationRepository(session).is_approved(user_id):
            raise VerificationRequired(
                "Akun kamu belum terverifikasi Campus Outfit."
            )
        profile = await ProfileRepository(session).get_by_user_id(user_id)
        if profile is None:
            raise ProfileIncomplete("Profil belum lengkap.")
        if require_discoverable and not user.discovery_enabled:
            raise DiscoveryDisabled("Akun tujuan sedang tidak menerima discovery.")
        return user, profile

    def validate_note(self, note: str | None) -> str | None:
        if note is None:
            return None
        cleaned = note.strip()
        if not cleaned:
            raise ValidationError("Pesan Love + Note tidak boleh kosong.")
        if len(cleaned) > LOVE_NOTE_MAX_LENGTH:
            raise ValidationError(
                f"Pesan Love + Note maksimal {LOVE_NOTE_MAX_LENGTH} karakter."
            )
        return cleaned

    async def like_user(
        self, sender_id: int, receiver_id: int, *, note: str | None = None
    ) -> LikeResult:
        if sender_id == receiver_id:
            raise SelfInteraction("Kamu tidak dapat menyukai profil sendiri.")
        validated_note = self.validate_note(note)

        async with self._session_factory() as session:
            async with session.begin():
                _, sender_profile = await self._validate_active_participant(
                    session, sender_id, require_discoverable=False
                )
                receiver_user, receiver_profile = await self._validate_active_participant(
                    session, receiver_id, require_discoverable=True
                )
                filter_row = await DiscoveryRepository(session).get_filter(sender_id)
                if filter_row is None:
                    allowed_preferences = {sender_profile.preference}
                else:
                    allowed_preferences = set(filter_row.preferences or [])
                if allowed_preferences and receiver_profile.preference not in allowed_preferences:
                    raise ValidationError(
                        "Preferensi profil tidak sesuai dengan filter pencarian kamu."
                    )

                likes_repo = LikesRepository(session)
                matching_repo = MatchingRepository(session)

                if await likes_repo.has_block_between(sender_id, receiver_id):
                    raise UserBlocked("Interaksi tidak dapat dilakukan.")

                await likes_repo.lock_users([sender_id, receiver_id])

                existing_like = await likes_repo.get_like(sender_id, receiver_id)
                if existing_like is not None:
                    match = await matching_repo.get_between(sender_id, receiver_id)
                    if match is not None and match.status == MatchStatus.ACTIVE.value:
                        # Match is active — user already liked and they are matched
                        return LikeResult(
                            liked=True,
                            already_liked=True,
                            match_created=False,
                            match_id=match.id,
                            match_status=match.status,
                            like_id=existing_like.id,
                            receiver_telegram_id=receiver_user.telegram_id,
                            new_like=False,
                        )
                    elif match is not None and match.status == MatchStatus.UNMATCHED.value:
                        # Match is unmatched — allow rematching by removing the old like
                        # and deleting the old match so a new match can be created
                        await likes_repo.delete_like(sender_id, receiver_id)
                        # Delete the old match so create_if_absent can create a new one
                        await matching_repo.delete_match(sender_id, receiver_id)
                        # Fall through to like creation logic below
                    else:
                        # No match exists (one-sided like case from before)
                        # Allow the like to proceed
                        pass  # fall through to like creation logic
                else:
                    # No existing like — proceed with normal flow
                    pass  # fall through to like creation logic

                if await likes_repo.get_pass(sender_id, receiver_id) is not None:
                    raise ValidationError("Kamu sudah melewati profil ini.")

                since = datetime.now(UTC) - timedelta(minutes=1)
                recent = await likes_repo.count_likes_since(sender_id, since)
                if recent >= self._settings.like_max_per_minute:
                    raise RateLimitExceeded("Terlalu banyak like dalam waktu singkat.")

                inserted_like_id = await likes_repo.add_like_if_absent(
                    sender_id, receiver_id, validated_note
                )
                if inserted_like_id is None:
                    existing = await likes_repo.get_like(sender_id, receiver_id)
                    match = await matching_repo.get_between(sender_id, receiver_id)
                    return LikeResult(
                        liked=True,
                        already_liked=True,
                        match_created=False,
                        match_id=match.id if match is not None else None,
                        match_status=match.status if match is not None else None,
                        like_id=existing.id if existing is not None else None,
                        receiver_telegram_id=receiver_user.telegram_id,
                        new_like=False,
                    )

                reciprocal = await likes_repo.get_like(receiver_id, sender_id)
                if reciprocal is None:
                    logger.info(
                        "like_created",
                        extra={"sender_id": sender_id, "receiver_id": receiver_id},
                    )
                    return LikeResult(
                        liked=True,
                        already_liked=False,
                        match_created=False,
                        match_id=None,
                        match_status=None,
                        like_id=inserted_like_id,
                        receiver_telegram_id=receiver_user.telegram_id,
                        new_like=True,
                    )

                match, created = await matching_repo.create_if_absent(sender_id, receiver_id)
                logger.info(
                    "match_created" if created else "match_already_exists",
                    extra={
                        "match_id": match.id,
                        "user_a": sender_id,
                        "user_b": receiver_id,
                        "status": match.status,
                    },
                )
                return LikeResult(
                    liked=True,
                    already_liked=False,
                    match_created=created and match.status == MatchStatus.ACTIVE.value,
                    match_id=match.id,
                    match_status=match.status,
                    like_id=inserted_like_id,
                    receiver_telegram_id=receiver_user.telegram_id,
                    new_like=True,
                )

    async def list_incoming_likes(
        self, user_id: int, *, limit: int, offset: int
    ) -> tuple[list[IncomingLikeView], int]:
        async with self._session_factory() as session:
            await self._validate_active_participant(
                session, user_id, require_discoverable=False
            )
            repo = LikesRepository(session)
            rows = await repo.list_incoming_likes(user_id, limit=limit, offset=offset)
            total = await repo.count_incoming_likes(user_id)
            return [
                IncomingLikeView(
                    like_id=row.id,
                    sender_user_id=row.sender_id,
                    created_at=row.created_at,
                )
                for row in rows
            ], total

    async def get_incoming_like(
        self, user_id: int, like_id: int
    ) -> IncomingLikeView | None:
        async with self._session_factory() as session:
            await self._validate_active_participant(
                session, user_id, require_discoverable=False
            )
            row = await LikesRepository(session).get_pending_incoming_like(
                user_id, like_id
            )
            if row is None:
                return None
            return IncomingLikeView(
                like_id=row.id,
                sender_user_id=row.sender_id,
                created_at=row.created_at,
            )

    async def pass_user(self, sender_id: int, receiver_id: int) -> bool:
        if sender_id == receiver_id:
            raise SelfInteraction("Kamu tidak dapat melewati profil sendiri.")

        async with self._session_factory() as session:
            async with session.begin():
                await self._validate_active_participant(
                    session, sender_id, require_discoverable=False
                )
                await self._validate_active_participant(
                    session, receiver_id, require_discoverable=False
                )

                likes_repo = LikesRepository(session)
                if await likes_repo.has_block_between(sender_id, receiver_id):
                    raise UserBlocked("Interaksi tidak dapat dilakukan.")
                if await likes_repo.get_like(sender_id, receiver_id) is not None:
                    raise ValidationError("Kamu sudah menyukai profil ini.")

                inserted = await likes_repo.add_pass_if_absent(sender_id, receiver_id)
                if inserted:
                    logger.info(
                        "pass_created",
                        extra={"sender_id": sender_id, "receiver_id": receiver_id},
                    )
                return inserted
