from __future__ import annotations


async def test_discovery_returns_same_preference_candidate(
    make_user, discovery_service, profile_service
) -> None:
    viewer = await make_user(3001, preference="dating")
    candidate = await make_user(3002, name="Kandidat", preference="dating")
    await make_user(3003, name="Teman", preference="just_friend")

    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None
    assert result.user_id == candidate.id
    assert result.name == "Kandidat"
    assert result.preference == "dating"

    # Candidate must not see themselves.
    viewer_profile = await profile_service.get_profile(viewer.id)
    assert viewer_profile is not None
    seen_by_candidate = await discovery_service.get_next_candidate(candidate.id)
    assert seen_by_candidate is not None
    assert seen_by_candidate.user_id == viewer.id


async def test_discovery_does_not_filter_by_gender(make_user, discovery_service) -> None:
    viewer = await make_user(3010, gender="M", preference="dating")
    same_gender = await make_user(3011, gender="M", preference="dating")
    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None
    assert result.user_id == same_gender.id


async def test_discovery_excludes_hidden_inactive_unverified_and_incomplete(
    make_user, discovery_service, database
) -> None:
    from sqlalchemy import update

    from app.core.constants import AccountStatus
    from app.database.models import User

    viewer = await make_user(3020)
    await make_user(3021, discovery_enabled=False)
    suspended = await make_user(3022)
    unverified = await make_user(3023, verify=False, create_profile=False)
    incomplete = await make_user(3024, create_profile=False)

    async with database.session_factory() as session:
        async with session.begin():
            await session.execute(
                update(User)
                .where(User.id == suspended.id)
                .values(account_status=AccountStatus.SUSPENDED.value)
            )
    assert unverified.email_verified is False
    assert incomplete.id != viewer.id

    assert await discovery_service.get_next_candidate(viewer.id) is None

    visible = await make_user(3025, name="Terlihat")
    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None
    assert result.user_id == visible.id


async def test_discovery_excludes_liked_and_passed(
    make_user, discovery_service, likes_service
) -> None:
    viewer = await make_user(3030)
    liked = await make_user(3031, name="Liked")
    passed = await make_user(3032, name="Passed")
    remaining = await make_user(3033, name="Remaining")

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
    viewer = await make_user(3040)
    blocked_by_viewer = await make_user(3041)
    blocked_viewer = await make_user(3042)
    visible = await make_user(3043)

    await moderation_service.block_user(viewer.id, blocked_by_viewer.id)
    await moderation_service.block_user(blocked_viewer.id, viewer.id)

    result = await discovery_service.get_next_candidate(viewer.id)
    assert result is not None
    assert result.user_id == visible.id
