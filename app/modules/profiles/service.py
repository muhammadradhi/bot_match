"""Profile creation, editing, and visibility settings."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import AccountStatus
from app.core.exceptions import (
    AccountInactive,
    ProfileNotFound,
    UsernameRequired,
    UserNotFound,
    ValidationError,
    VerificationRequired,
)
from app.core.logging import get_logger
from app.database.models import Profile, User
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.authentication.service import normalize_telegram_username
from app.modules.profiles.repository import ProfileRepository
from app.modules.profiles.schemas import ProfileInput
from app.modules.verification.repository import VerificationRepository

logger = get_logger(__name__)

PROFILE_FIELDS = (
    "photo_file_id",
    "gender",
    "name",
    "academic_year",
    "faculty",
    "description",
    "preference",
)


def _first_error(exc: PydanticValidationError) -> str:
    errors = exc.errors()
    if errors:
        return str(errors[0].get("msg", "Data tidak valid."))
    return "Data tidak valid."


class ProfileService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    def validate_payload(
        self, payload: dict[str, Any], *, existing_faculty: str | None = None
    ) -> ProfileInput:
        try:
            validated = ProfileInput.model_validate(payload)
        except PydanticValidationError as exc:
            raise ValidationError(_first_error(exc)) from exc
        if validated.academic_year not in self._settings.valid_academic_years():
            raise ValidationError("Angkatan tidak valid.")
        if validated.faculty not in self._settings.faculties and (
            existing_faculty is None or validated.faculty != existing_faculty
        ):
            raise ValidationError("Fakultas tidak valid.")
        return validated

    async def get_profile(self, user_id: int) -> Profile | None:
        async with self._session_factory() as session:
            return await ProfileRepository(session).get_by_user_id(user_id)

    async def create_profile(self, user_id: int, payload: dict[str, Any]) -> Profile:
        validated = self.validate_payload(payload)
        try:
            async with self._session_factory() as session:
                async with session.begin():
                    users_repo = AuthenticationRepository(session)
                    user = await users_repo.get_user_by_id(user_id)
                    if user is None:
                        raise UserNotFound("Akun tidak ditemukan.")
                    if user.account_status != AccountStatus.ACTIVE:
                        raise AccountInactive("Akun kamu sedang tidak aktif.")
                    if normalize_telegram_username(user.telegram_username) is None:
                        raise UsernameRequired(
                            "Username Telegram wajib diatur sebelum melengkapi profil."
                        )
                    if not await VerificationRepository(session).is_approved(user_id):
                        raise VerificationRequired(
                            "Akun kamu belum terverifikasi Campus Outfit."
                        )
                    profiles_repo = ProfileRepository(session)
                    if await profiles_repo.get_by_user_id(user_id) is not None:
                        raise ValidationError("Profil sudah ada.")
                    profile = Profile(
                        user_id=user_id,
                        photo_file_id=validated.photo_file_id,
                        gender=validated.gender.value,
                        name=validated.name,
                        academic_year=validated.academic_year,
                        faculty=validated.faculty,
                        description=validated.description,
                        preference=validated.preference.value,
                    )
                    await profiles_repo.add(profile)
                    logger.info("profile_created", extra={"user_id": user_id})
                    return profile
        except IntegrityError as exc:
            raise ValidationError("Profil sudah ada.") from exc

    async def update_profile(self, user_id: int, changes: dict[str, Any]) -> Profile:
        unknown = set(changes) - set(PROFILE_FIELDS)
        if unknown:
            raise ValidationError("Field profil tidak dikenal.")
        async with self._session_factory() as session:
            async with session.begin():
                users_repo = AuthenticationRepository(session)
                user = await users_repo.get_user_by_id(user_id)
                if user is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                if user.account_status != AccountStatus.ACTIVE:
                    raise AccountInactive("Akun kamu sedang tidak aktif.")
                if normalize_telegram_username(user.telegram_username) is None:
                    raise UsernameRequired(
                        "Username Telegram wajib diatur sebelum mengubah profil."
                    )
                if not await VerificationRepository(session).is_approved(user_id):
                    raise VerificationRequired(
                        "Akun kamu belum terverifikasi Campus Outfit."
                    )
                profiles_repo = ProfileRepository(session)
                profile = await profiles_repo.get_by_user_id(user_id)
                if profile is None:
                    raise ProfileNotFound("Profil belum dibuat.")
                merged = {field: getattr(profile, field) for field in PROFILE_FIELDS}
                merged.update(changes)
                validated = self.validate_payload(
                    merged, existing_faculty=profile.faculty
                )
                profile.photo_file_id = validated.photo_file_id
                profile.gender = validated.gender.value
                profile.name = validated.name
                profile.academic_year = validated.academic_year
                profile.faculty = validated.faculty
                profile.description = validated.description
                profile.preference = validated.preference.value
                await session.flush()
                logger.info("profile_updated", extra={"user_id": user_id})
                return profile

    async def set_discovery_enabled(self, user_id: int, enabled: bool) -> User:
        async with self._session_factory() as session:
            async with session.begin():
                repo = AuthenticationRepository(session)
                user = await repo.get_user_by_id(user_id)
                if user is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                if user.account_status != AccountStatus.ACTIVE:
                    raise AccountInactive("Akun kamu sedang tidak aktif.")
                if not await VerificationRepository(session).is_approved(user_id):
                    raise VerificationRequired(
                        "Akun kamu belum terverifikasi Campus Outfit."
                    )
                user.discovery_enabled = enabled
                await session.flush()
                logger.info(
                    "discovery_visibility_changed", extra={"user_id": user_id, "enabled": enabled}
                )
                return user
