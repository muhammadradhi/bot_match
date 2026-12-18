from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import func, select

from app.core.exceptions import (
    RateLimitExceeded,
    SelfInteraction,
    UserBlocked,
    ValidationError,
)
from app.database.models import Like, Match


async def test_one_sided_like_creates_no_match(make_user, likes_service, matching_service) -> None:
    alice = await make_user(4001, name="Alice")
    bob = await make_user(4002, name="Bob")

    result = await likes_service.like_user(alice.id, bob.id)
    assert result.liked
    assert not result.match_created
    assert result.match_id is None
    assert await matching_service.list_matches(alice.id) == []


async def test_mutual_like_creates_single_match(make_user, likes_service, matching_service) -> None:
    alice = await make_user(4010, name="Alice")
    bob = await make_user(4011, name="Bob")

    first = await likes_service.like_user(alice.id, bob.id)
    assert not first.match_created
    second = await likes_service.like_user(bob.id, alice.id)
    assert second.match_created
    assert second.match_id is not None

    alice_matches = await matching_service.list_matches(alice.id)
    bob_matches = await matching_service.list_matches(bob.id)
    assert len(alice_matches) == 1
    assert len(bob_matches) == 1
    assert alice_matches[0].other_user_id == bob.id
    assert bob_matches[0].other_user_id == alice.id
    assert alice_matches[0].other_profile.name == "Bob"
    assert bob_matches[0].other_profile.name == "Alice"

    duplicate = await likes_service.like_user(bob.id, alice.id)
    assert duplicate.already_liked
    assert duplicate.match_created is False
    assert duplicate.match_id == second.match_id


async def test_like_requires_same_preference(make_user, likes_service) -> None:
    alice = await make_user(4095, preference="dating")
    bob = await make_user(4096, preference="just_friend")
    with pytest.raises(ValidationError):
        await likes_service.like_user(alice.id, bob.id)


async def test_self_like_and_self_pass_rejected(make_user, likes_service) -> None:
    alice = await make_user(4020)
    with pytest.raises(SelfInteraction):
        await likes_service.like_user(alice.id, alice.id)
    with pytest.raises(SelfInteraction):
        await likes_service.pass_user(alice.id, alice.id)


async def test_cannot_like_after_pass(make_user, likes_service) -> None:
    alice = await make_user(4030)
    bob = await make_user(4031)
    await likes_service.pass_user(alice.id, bob.id)
    with pytest.raises(ValidationError):
        await likes_service.like_user(alice.id, bob.id)


async def test_pass_is_idempotent(make_user, likes_service) -> None:
    alice = await make_user(4040)
    bob = await make_user(4041)
    assert await likes_service.pass_user(alice.id, bob.id) is True
    assert await likes_service.pass_user(alice.id, bob.id) is False


async def test_blocked_pair_cannot_like_or_pass(
    make_user, likes_service, moderation_service
) -> None:
    alice = await make_user(4050)
    bob = await make_user(4051)
    await moderation_service.block_user(alice.id, bob.id)

    with pytest.raises(UserBlocked):
        await likes_service.like_user(alice.id, bob.id)
    with pytest.raises(UserBlocked):
        await likes_service.like_user(bob.id, alice.id)
    with pytest.raises(UserBlocked):
        await likes_service.pass_user(bob.id, alice.id)


async def test_like_rate_limit(make_user, likes_service, settings) -> None:
    sender = await make_user(4060)
    targets = [await make_user(4061 + index) for index in range(settings.like_max_per_minute + 1)]
    for target in targets[: settings.like_max_per_minute]:
        await likes_service.like_user(sender.id, target.id)
    with pytest.raises(RateLimitExceeded):
        await likes_service.like_user(sender.id, targets[-1].id)


async def test_concurrent_reciprocal_likes_create_one_match(
    make_user, likes_service, database
) -> None:
    alice = await make_user(4070)
    bob = await make_user(4071)

    results = await asyncio.gather(
        likes_service.like_user(alice.id, bob.id),
        likes_service.like_user(bob.id, alice.id),
    )
    assert any(result.match_created for result in results)
    assert sum(1 for result in results if result.match_created) == 1

    async with database.session_factory() as session:
        like_count = (await session.execute(select(func.count(Like.id)))).scalar_one()
        match_count = (await session.execute(select(func.count(Match.id)))).scalar_one()
    assert like_count == 2
    assert match_count == 1


async def test_duplicate_concurrent_likes_are_safe(make_user, likes_service, database) -> None:
    alice = await make_user(4080)
    bob = await make_user(4081)
    await likes_service.like_user(alice.id, bob.id)

    results = await asyncio.gather(
        likes_service.like_user(alice.id, bob.id),
        likes_service.like_user(alice.id, bob.id),
    )
    assert all(result.liked for result in results)
    async with database.session_factory() as session:
        like_count = (
            await session.execute(
                select(func.count(Like.id)).where(
                    Like.sender_id == alice.id, Like.receiver_id == bob.id
                )
            )
        ).scalar_one()
    assert like_count == 1


async def test_match_detail_unmatch_and_ownership(
    make_user, likes_service, matching_service
) -> None:
    alice = await make_user(4090, name="Alice")
    bob = await make_user(4091, name="Bob")
    charlie = await make_user(4092, name="Charlie")
    await likes_service.like_user(alice.id, bob.id)
    result = await likes_service.like_user(bob.id, alice.id)
    assert result.match_id is not None

    detail = await matching_service.get_match_detail(alice.id, result.match_id)
    assert detail.other_user_id == bob.id
    assert detail.status == "active"

    from app.core.exceptions import MatchNotFound

    with pytest.raises(MatchNotFound):
        await matching_service.get_match_detail(charlie.id, result.match_id)
    with pytest.raises(MatchNotFound):
        await matching_service.unmatch(charlie.id, result.match_id)

    assert await matching_service.unmatch(alice.id, result.match_id) is True
    assert await matching_service.unmatch(alice.id, result.match_id) is False
    assert await matching_service.list_matches(alice.id) == []
    assert await matching_service.list_matches(bob.id) == []

    stale = await likes_service.like_user(bob.id, alice.id)
    assert stale.already_liked
    assert stale.match_created is False
    assert stale.match_status == "unmatched"

    notification = await matching_service.get_notification_data(result.match_id)
    assert notification is not None
    assert notification.user_one_telegram_id == alice.telegram_id
    assert notification.user_two_telegram_id == bob.telegram_id
