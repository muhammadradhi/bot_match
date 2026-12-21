from __future__ import annotations

import pytest

from app.core.exceptions import (
    ProfileNotFound,
    ValidationError,
    VerificationRequired,
)
from app.modules.verification.repository import VerificationRepository
from tests.conftest import ADMIN_TELEGRAM_ID, VALID_PHOTO_BYTES


def payload(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "photo_file_id": "photo-1",
        "gender": "F",
        "name": "Siti",
        "academic_year": 2023,
        "faculty": "Fakultas A",
        "description": "Halo semua!",
        "preference": "study_buddy",
    }
    data.update(overrides)
    return data


async def test_profile_requires_approved_campus_outfit(
    make_user, auth_service, profile_service, verification_service, database
) -> None:
    user = await make_user(2001, verify=False, create_profile=False)
    with pytest.raises(VerificationRequired):
        await profile_service.create_profile(user.id, payload())

    await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)
    with pytest.raises(VerificationRequired):
        await profile_service.create_profile(user.id, payload())

    async with database.session_factory() as session:
        pending = await VerificationRepository(session).get_pending_for_user(user.id)
    assert pending is not None
    await verification_service.decide(pending.id, ADMIN_TELEGRAM_ID, approve=False)
    with pytest.raises(VerificationRequired):
        await profile_service.create_profile(user.id, payload())

    await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)
    async with database.session_factory() as session:
        pending = await VerificationRepository(session).get_pending_for_user(user.id)
    assert pending is not None
    await verification_service.decide(pending.id, ADMIN_TELEGRAM_ID, approve=True)

    profile = await profile_service.create_profile(user.id, payload())
    assert profile.user_id == user.id
    assert profile.photo_file_id == "photo-1"
    assert profile.gender == "F"
    assert profile.name == "Siti"
    assert profile.academic_year == 2023
    assert profile.faculty == "Fakultas A"
    assert profile.description == "Halo semua!"
    assert profile.preference == "study_buddy"


async def test_profile_description_can_be_omitted(make_user, profile_service) -> None:
    user = await make_user(2009, create_profile=False)
    data = payload()
    data.pop("description")
    profile = await profile_service.create_profile(user.id, data)
    assert profile.description is None

    cleared = await profile_service.update_profile(user.id, {"description": None})
    assert cleared.description is None


async def test_profile_cannot_be_created_twice(make_user, profile_service) -> None:
    user = await make_user(2002)
    with pytest.raises(ValidationError):
        await profile_service.create_profile(user.id, payload())


async def test_profile_update_changes_only_requested_fields(make_user, profile_service) -> None:
    user = await make_user(2003, name="Awal", preference="dating")
    updated = await profile_service.update_profile(user.id, {"name": "Baru", "gender": "F"})
    assert updated.name == "Baru"
    assert updated.gender == "F"
    assert updated.preference == "dating"

    updated = await profile_service.update_profile(
        user.id, {"photo_file_id": "photo-new", "preference": "just_friend"}
    )
    assert updated.photo_file_id == "photo-new"
    assert updated.preference == "just_friend"
    assert updated.name == "Baru"

    cleared = await profile_service.update_profile(user.id, {"description": None})
    assert cleared.description is None
    assert cleared.name == "Baru"


async def test_profile_update_rejects_unknown_field(make_user, profile_service) -> None:
    user = await make_user(2004)
    with pytest.raises(ValidationError):
        await profile_service.update_profile(user.id, {"email": "hack@example.com"})


async def test_profile_update_validates_merged_payload(make_user, profile_service) -> None:
    user = await make_user(2005)
    with pytest.raises(ValidationError):
        await profile_service.update_profile(user.id, {"faculty": "Fakultas Z"})
    with pytest.raises(ValidationError):
        await profile_service.update_profile(user.id, {"description": "x" * 501})


async def test_profile_update_preserves_legacy_faculty_value(
    make_user, profile_service, database
) -> None:
    from sqlalchemy import select

    from app.database.models import Profile

    user = await make_user(2007, name="Legacy User")
    legacy_faculty = "Fakultas Komunikasi dan Bisnis"
    async with database.session_factory() as session:
        async with session.begin():
            profile = (
                await session.execute(
                    select(Profile).where(Profile.user_id == user.id)
                )
            ).scalar_one()
            profile.faculty = legacy_faculty

    updated = await profile_service.update_profile(user.id, {"name": "Nama Baru"})
    assert updated.name == "Nama Baru"
    assert updated.faculty == legacy_faculty


async def test_profile_update_missing_profile(auth_service, profile_service, make_user) -> None:
    user = await make_user(2006, create_profile=False)
    with pytest.raises(ProfileNotFound):
        await profile_service.update_profile(user.id, {"name": "Test"})


async def test_profile_update_requires_approved_campus_outfit(
    make_user, profile_service, database
) -> None:
    from sqlalchemy import update

    from app.database.models import CampusOutfitVerification

    user = await make_user(2010)
    async with database.session_factory() as session:
        async with session.begin():
            await session.execute(
                update(CampusOutfitVerification)
                .where(CampusOutfitVerification.user_id == user.id)
                .values(status="REJECTED")
            )
    with pytest.raises(VerificationRequired):
        await profile_service.update_profile(user.id, {"name": "Baru"})


async def test_discovery_visibility_toggle(make_user, profile_service) -> None:
    user = await make_user(2007)
    assert user.discovery_enabled is True
    disabled = await profile_service.set_discovery_enabled(user.id, False)
    assert disabled.discovery_enabled is False
    fetched = await profile_service.get_profile(user.id)
    assert fetched is not None
    enabled = await profile_service.set_discovery_enabled(user.id, True)
    assert enabled.discovery_enabled is True


async def test_profile_persists_exactly_seven_user_facing_fields(
    make_user, profile_service
) -> None:
    user = await make_user(2008)
    profile = await profile_service.get_profile(user.id)
    assert profile is not None
    columns = {
        "photo_file_id",
        "gender",
        "name",
        "academic_year",
        "faculty",
        "description",
        "preference",
    }
    assert columns <= set(profile.__table__.columns.keys())
    technical = {"id", "user_id", "created_at", "updated_at"}
    assert set(profile.__table__.columns.keys()) == columns | technical
