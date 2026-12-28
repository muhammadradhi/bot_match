from __future__ import annotations

import pytest
from sqlalchemy import select, update

from app.core.constants import AccountStatus
from app.core.exceptions import ValidationError, VerificationRequired
from app.database.models import DiscoveryFilter, User


async def test_discovery_returns_same_preference_candidate(make_user, discovery_service) -> None:
    viewer = await make_user(3001, preference="dating")
    candidate = await make_user(3002, name="Kandidat", preference="dating")
    await make_user(3003, name="Teman", preference="just_friend")

    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None
    assert result.user_id == candidate.id
    assert result.name == "Kandidat"
    assert result.preference == "dating"

    seen_by_candidate = await discovery_service.get_next_candidate(candidate.id)
    assert seen_by_candidate is not None
    assert seen_by_candidate.user_id == viewer.id


async def test_discovery_does_not_filter_by_gender_by_default(make_user, discovery_service) -> None:
    viewer = await make_user(3010, gender="M", preference="dating")
    same_gender = await make_user(3011, gender="M", preference="dating")
    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None
    assert result.user_id == same_gender.id


async def test_explicit_faculty_year_and_gender_filters(make_user, discovery_service) -> None:
    viewer = await make_user(3012, preference="dating")
    bob = await make_user(
        3013,
        name="Bob",
        gender="M",
        preference="dating",
        academic_year=2023,
        faculty="Fakultas A",
    )
    carol = await make_user(
        3014,
        name="Carol",
        gender="F",
        preference="dating",
        academic_year=2023,
        faculty="Fakultas B",
    )
    dave = await make_user(
        3015,
        name="Dave",
        gender="M",
        preference="dating",
        academic_year=2022,
        faculty="Fakultas B",
    )

    view = await discovery_service.update_filters(viewer.id, genders=["F"])
    assert view.genders == ("F",)
    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None and result.user_id == carol.id

    view = await discovery_service.update_filters(viewer.id, faculties=["Fakultas B"])
    assert view.genders == ("F",)  # untouched filter remains stored
    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None and result.user_id == carol.id

    view = await discovery_service.update_filters(viewer.id, genders=[], academic_years=[2022])
    assert view.genders == () and view.academic_years == (2022,)
    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None and result.user_id == dave.id
    assert bob.id not in {result.user_id}


async def test_filters_empty_list_means_all_and_reset_restores_default(
    make_user, discovery_service
) -> None:
    viewer = await make_user(3020, preference="dating")
    friend = await make_user(3021, preference="just_friend")
    study = await make_user(3022, preference="study_buddy")

    default_view = await discovery_service.get_filters(viewer.id)
    assert default_view.preferences == ("dating",)
    assert default_view.all_faculties and default_view.all_academic_years
    assert default_view.all_genders
    assert await discovery_service.get_next_candidate(viewer.id) is None

    stored = await discovery_service.update_filters(viewer.id, preferences=[])
    assert stored.preferences == ()
    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None and result.user_id in {friend.id, study.id}

    reset = await discovery_service.reset_filters(viewer.id)
    assert reset.preferences == ("dating",)
    assert await discovery_service.get_next_candidate(viewer.id) is None


async def test_filter_validation_and_verification_gate(
    make_user, discovery_service, database
) -> None:
    unverified = await make_user(3025, verify=False, create_profile=False)
    with pytest.raises(VerificationRequired):
        await discovery_service.update_filters(unverified.id, genders=["M"])

    viewer = await make_user(3026)
    bad_updates = [
        {"faculties": ["Fakultas Z"]},
        {"academic_years": [1999]},
        {"genders": ["X"]},
        {"preferences": ["friends"]},
    ]
    for bad in bad_updates:
        with pytest.raises(ValidationError):
            await discovery_service.update_filters(viewer.id, **bad)
    async with database.session_factory() as session:
        rows = (await session.execute(select(DiscoveryFilter))).scalars().all()
    assert rows == []

    valid = await discovery_service.update_filters(
        viewer.id,
        faculties=["Fakultas A"],
        academic_years=[2023],
        genders=["M", "F"],
        preferences=["dating", "study_buddy"],
    )
    assert valid.faculties == ("Fakultas A",)
    assert valid.academic_years == (2023,)
    assert valid.genders == ("M", "F")
    assert valid.preferences == ("dating", "study_buddy")


async def test_discovery_excludes_hidden_inactive_unverified_and_incomplete(
    make_user, discovery_service, database, admin_service
) -> None:
    viewer = await make_user(3030)
    await make_user(3031, discovery_enabled=False)
    suspended = await make_user(3032)
    unverified = await make_user(3033, verify=False, create_profile=False)
    incomplete = await make_user(3034, create_profile=False)

    async with database.session_factory() as session:
        async with session.begin():
            await session.execute(
                update(User)
                .where(User.id == suspended.id)
                .values(account_status=AccountStatus.SUSPENDED.value)
            )
    assert await admin_service.get_stats(999999) is not None
    assert unverified.id != viewer.id
    assert incomplete.id != viewer.id

    assert await discovery_service.get_next_candidate(viewer.id) is None

    visible = await make_user(3035, name="Terlihat")
    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None
    assert result.user_id == visible.id


async def test_discovery_excludes_liked_and_passed(
    make_user, discovery_service, likes_service
) -> None:
    viewer = await make_user(3040)
    liked = await make_user(3041, name="Liked")
    passed = await make_user(3042, name="Passed")
    remaining = await make_user(3043, name="Remaining")

    await likes_service.like_user(viewer.id, liked.id)
    await likes_service.pass_user(viewer.id, passed.id)

    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None
    assert result.user_id == remaining.id

    await likes_service.pass_user(viewer.id, remaining.id)
    assert await discovery_service.get_next_candidate(viewer.id) is None


async def test_discovery_excludes_blocked_in_both_directions(
    make_user, discovery_service, moderation_service
) -> None:
    viewer = await make_user(3050)
    blocked_by_viewer = await make_user(3051)
    blocked_viewer = await make_user(3052)
    visible = await make_user(3053)

    await moderation_service.block_user(viewer.id, blocked_by_viewer.id)
    await moderation_service.block_user(blocked_viewer.id, viewer.id)

    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None
    assert result.user_id == visible.id
