from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import func, select

from app.core.exceptions import (
    AccountInactive,
    MatchNotFound,
    RateLimitExceeded,
    SelfInteraction,
    UserBlocked,
    UsernameRequired,
    ValidationError,
    VerificationRequired,
)
from app.database.models import Block, CampusOutfitVerification, Like, Match, Pass, User


async def test_one_sided_like_creates_no_match(make_user, likes_service, matching_service) -> None:
    alice = await make_user(4001, name="Alice")
    bob = await make_user(4002, name="Bob")

    result = await likes_service.like_user(alice.id, bob.id)
    assert result.liked
    assert not result.match_created
    assert result.match_id is None
    assert await matching_service.list_matches(alice.id) == []


async def test_like_requires_approved_campus_outfit(make_user, likes_service) -> None:
    alice = await make_user(4003, verify=False, create_profile=False)
    bob = await make_user(4004)
    with pytest.raises(VerificationRequired):
        await likes_service.like_user(alice.id, bob.id)
    with pytest.raises(VerificationRequired):
        await likes_service.pass_user(alice.id, bob.id)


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


async def test_like_requires_same_preference_by_default(make_user, likes_service) -> None:
    alice = await make_user(4095, preference="dating")
    bob = await make_user(4096, preference="just_friend")
    with pytest.raises(ValidationError):
        await likes_service.like_user(alice.id, bob.id)


async def test_like_allows_cross_preference_when_sender_filter_selects_it(
    make_user, likes_service, discovery_service
) -> None:
    alice = await make_user(4097, preference="dating")
    bob = await make_user(4098, preference="study_buddy")
    carol = await make_user(4099, preference="just_friend")

    await discovery_service.update_filters(alice.id, preferences=["study_buddy"])
    result = await likes_service.like_user(alice.id, bob.id)
    assert result.liked
    with pytest.raises(ValidationError):
        await likes_service.like_user(alice.id, carol.id)

    # Explicit empty preference filter means "Semua Preferensi".
    await discovery_service.update_filters(alice.id, preferences=[])
    assert (await likes_service.like_user(alice.id, carol.id)).liked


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
    notification = await matching_service.get_notification_data(result.match_id)
    assert notification is not None
    assert notification.user_one_telegram_id == alice.telegram_id
    assert notification.user_two_telegram_id == bob.telegram_id

    with pytest.raises(MatchNotFound):
        await matching_service.get_match_detail(charlie.id, result.match_id)
    with pytest.raises(MatchNotFound):
        await matching_service.unmatch(charlie.id, result.match_id)

    assert await matching_service.unmatch(alice.id, result.match_id) is True
    assert await matching_service.unmatch(alice.id, result.match_id) is False
    assert await matching_service.list_matches(alice.id) == []
    assert await matching_service.list_matches(bob.id) == []

    relike = await likes_service.like_user(bob.id, alice.id)
    assert relike.liked
    assert relike.already_liked is False
    assert relike.match_created is False
    assert relike.match_status == "unmatched"
    assert await matching_service.list_matches(alice.id) == []

    rematch = await likes_service.like_user(alice.id, bob.id)
    assert rematch.match_created is True
    assert rematch.match_id == result.match_id
    assert rematch.match_status == "active"

    assert await matching_service.get_notification_data(result.match_id) is not None


async def test_unmatch_allows_rediscovery_relike_and_new_match(
    make_user,
    likes_service,
    matching_service,
    discovery_service,
    database,
) -> None:
    alice = await make_user(4300, name="Alice")
    bob = await make_user(4301, name="Bob")

    await likes_service.like_user(alice.id, bob.id, note="Halo Bob")
    created = await likes_service.like_user(bob.id, alice.id, note="Halo Alice")
    assert created.match_created is True
    assert created.match_id is not None
    match_id = created.match_id

    assert await matching_service.unmatch(alice.id, match_id) is True

    async with database.session_factory() as session:
        retained = (
            (
                await session.execute(
                    select(Like).where(
                        Like.sender_id.in_([alice.id, bob.id]),
                        Like.receiver_id.in_([alice.id, bob.id]),
                    )
                )
            )
            .scalars()
            .all()
        )
        blocks = (await session.execute(select(Block))).scalars().all()
        passes = (await session.execute(select(Pass))).scalars().all()
    assert len(retained) == 2
    assert blocks == []
    assert passes == []

    alice_candidate = await discovery_service.get_next_candidate(alice.id)
    assert alice_candidate is not None
    assert alice_candidate.user_id == bob.id
    bob_candidate = await discovery_service.get_next_candidate(bob.id)
    assert bob_candidate is not None
    assert bob_candidate.user_id == alice.id

    alice_relike = await likes_service.like_user(alice.id, bob.id)
    assert alice_relike.liked is True
    assert alice_relike.match_created is False
    assert await matching_service.list_matches(alice.id) == []

    bob_still_sees_alice = await discovery_service.get_next_candidate(bob.id)
    assert bob_still_sees_alice is not None
    assert bob_still_sees_alice.user_id == alice.id

    bob_relike = await likes_service.like_user(bob.id, alice.id)
    assert bob_relike.liked is True
    assert bob_relike.match_created is True
    assert bob_relike.match_id == match_id
    assert bob_relike.match_status == "active"

    matches = await matching_service.list_matches(alice.id)
    assert len(matches) == 1
    assert matches[0].match_id == match_id
    assert matches[0].status == "active"

    carol = await make_user(4302, name="Carol")
    dave = await make_user(4303, name="Dave")
    unrelated_like = await likes_service.like_user(carol.id, dave.id)
    assert unrelated_like.new_like is True
    assert unrelated_like.like_id is not None
    incoming = await likes_service.get_incoming_like(dave.id, unrelated_like.like_id)
    assert incoming is not None and incoming.sender_user_id == carol.id


async def test_unmatch_then_block_still_prevents_discovery_and_relike(
    make_user,
    likes_service,
    matching_service,
    moderation_service,
    discovery_service,
) -> None:
    alice = await make_user(4310, name="Alice")
    bob = await make_user(4311, name="Bob")

    await likes_service.like_user(alice.id, bob.id)
    created = await likes_service.like_user(bob.id, alice.id)
    assert created.match_id is not None
    assert await matching_service.unmatch(alice.id, created.match_id) is True
    assert await moderation_service.block_user(alice.id, bob.id) is True

    assert await discovery_service.get_next_candidate(alice.id) is None
    assert await discovery_service.get_next_candidate(bob.id) is None
    with pytest.raises(UserBlocked):
        await likes_service.like_user(alice.id, bob.id)
    with pytest.raises(UserBlocked):
        await likes_service.like_user(bob.id, alice.id)


async def test_active_match_reveals_username_without_consent(
    make_user, likes_service, matching_service
) -> None:
    alice = await make_user(4100, name="Alice", username="@Alice_User")
    bob = await make_user(4101, name="Bob", username="bob_user")
    await likes_service.like_user(alice.id, bob.id)
    result = await likes_service.like_user(bob.id, alice.id)
    assert result.match_id is not None
    match_id = result.match_id

    alice_view = await matching_service.get_match_detail(alice.id, match_id)
    assert alice_view.other_username == "bob_user"
    assert alice_view.chat_url == "https://t.me/bob_user"
    assert alice_view.contact_available is True

    bob_view = await matching_service.get_match_detail(bob.id, match_id)
    assert bob_view.other_username == "alice_user"
    assert bob_view.chat_url == "https://t.me/alice_user"
    assert bob_view.contact_available is True

    charlie = await make_user(4102, name="Charlie")
    with pytest.raises(MatchNotFound):
        await matching_service.unmatch(charlie.id, match_id)
    with pytest.raises(MatchNotFound):
        await matching_service.get_match_detail(charlie.id, match_id)

    await matching_service.unmatch(bob.id, match_id)
    unmatched = await matching_service.get_match_detail(alice.id, match_id)
    assert unmatched.status == "unmatched"
    assert unmatched.other_username is None
    assert unmatched.chat_url is None
    assert unmatched.contact_available is False


async def test_active_match_reflects_latest_telegram_username(
    make_user, likes_service, matching_service, auth_service
) -> None:
    alice = await make_user(4103, name="Alice", username="alice_old")
    bob = await make_user(4104, name="Bob", username="bob_old")
    await likes_service.like_user(alice.id, bob.id)
    result = await likes_service.like_user(bob.id, alice.id)
    assert result.match_id is not None
    match_id = result.match_id

    before = await matching_service.get_match_detail(alice.id, match_id)
    assert before.other_username == "bob_old"
    assert before.chat_url == "https://t.me/bob_old"

    await auth_service.update_telegram_username(bob.telegram_id, "  @Bob_New ")
    await auth_service.update_telegram_username(alice.telegram_id, "@Alice_New")

    alice_view = await matching_service.get_match_detail(alice.id, match_id)
    assert alice_view.other_username == "bob_new"
    assert alice_view.chat_url == "https://t.me/bob_new"
    assert alice_view.other_username != "bob_old"

    bob_view = await matching_service.get_match_detail(bob.id, match_id)
    assert bob_view.other_username == "alice_new"
    assert bob_view.chat_url == "https://t.me/alice_new"

    alice_list = await matching_service.list_matches(alice.id)
    assert len(alice_list) == 1
    assert alice_list[0].other_username == "bob_new"
    assert alice_list[0].chat_url == "https://t.me/bob_new"

    notification = await matching_service.get_notification_data(match_id)
    assert notification is not None
    assert notification.user_one_username == "alice_new"
    assert notification.user_two_username == "bob_new"


async def test_like_requires_telegram_username(
    make_user, likes_service, matching_service, profile_service, discovery_service
) -> None:
    alice = await make_user(
        4110,
        name="Alice",
        username=None,
        verify=True,
        create_profile=False,
    )
    bob = await make_user(4111, name="Bob", username=None, create_profile=False)

    with pytest.raises(UsernameRequired):
        await profile_service.create_profile(
            alice.id,
            {
                "photo_file_id": "photo",
                "gender": "M",
                "name": "Alice",
                "academic_year": 2023,
                "faculty": "Fakultas A",
                "description": None,
                "preference": "dating",
            },
        )
    with pytest.raises(UsernameRequired):
        await likes_service.like_user(alice.id, bob.id)
    with pytest.raises(UsernameRequired):
        await discovery_service.get_next_candidate(alice.id)


async def test_love_note_persists_and_is_private_until_match(
    make_user, likes_service, matching_service
) -> None:
    alice = await make_user(4120, name="Alice")
    bob = await make_user(4121, name="Bob")

    with pytest.raises(ValidationError):
        await likes_service.like_user(alice.id, bob.id, note="   ")
    with pytest.raises(ValidationError):
        await likes_service.like_user(alice.id, bob.id, note="x" * 201)

    result = await likes_service.like_user(alice.id, bob.id, note="  Halo Bob!  ")
    assert result.liked
    assert await matching_service.list_matches(bob.id) == []

    second = await likes_service.like_user(bob.id, alice.id, note="Halo Alice!")
    assert second.match_created and second.match_id is not None

    alice_view = await matching_service.get_match_detail(alice.id, second.match_id)
    bob_view = await matching_service.get_match_detail(bob.id, second.match_id)
    assert alice_view.incoming_note == "Halo Alice!"
    assert bob_view.incoming_note == "Halo Bob!"

    notification = await matching_service.get_notification_data(second.match_id)
    assert notification is not None
    assert notification.note_for_user_one == "Halo Alice!"
    assert notification.note_for_user_two == "Halo Bob!"

    await matching_service.unmatch(alice.id, second.match_id)
    inactive = await matching_service.get_match_detail(bob.id, second.match_id)
    assert inactive.incoming_note is None
    assert inactive.chat_url is None


async def test_matching_service_requires_active_approved_caller(
    make_user, likes_service, matching_service, database
) -> None:
    alice = await make_user(4200, name="Alice")
    bob = await make_user(4201, name="Bob")
    await likes_service.like_user(alice.id, bob.id)
    result = await likes_service.like_user(bob.id, alice.id)
    assert result.match_id is not None
    match_id = result.match_id

    async def set_actor_state(account_status: str, verification_status: str) -> None:
        async with database.session_factory() as session:
            async with session.begin():
                actor = await session.get(User, alice.id)
                assert actor is not None
                actor.account_status = account_status
                rows = (
                    (
                        await session.execute(
                            select(CampusOutfitVerification).where(
                                CampusOutfitVerification.user_id == alice.id
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                assert rows
                for row in rows:
                    row.status = verification_status

    cases = [
        ("active", "PENDING_REVIEW", VerificationRequired),
        ("active", "REJECTED", VerificationRequired),
        ("suspended", "APPROVED", AccountInactive),
        ("banned", "APPROVED", AccountInactive),
    ]
    for account_status, verification_status, expected in cases:
        await set_actor_state(account_status, verification_status)
        with pytest.raises(expected):
            await matching_service.list_matches(alice.id)
        with pytest.raises(expected):
            await matching_service.get_match_detail(alice.id, match_id)
        with pytest.raises(expected):
            await matching_service.unmatch(alice.id, match_id)

    await set_actor_state("active", "APPROVED")
    assert len(await matching_service.list_matches(alice.id)) == 1
    detail = await matching_service.get_match_detail(alice.id, match_id)
    assert detail.status == "active"
    assert await matching_service.unmatch(alice.id, match_id) is True


async def test_love_note_accepts_exact_200_character_limit(
    make_user, likes_service, database
) -> None:
    alice = await make_user(4130, name="Alice")
    bob = await make_user(4131, name="Bob")
    note = "x" * 200
    result = await likes_service.like_user(alice.id, bob.id, note=note)
    assert result.liked
    async with database.session_factory() as session:
        stored = (
            await session.execute(
                select(Like).where(
                    Like.sender_id == alice.id,
                    Like.receiver_id == bob.id,
                )
            )
        ).scalar_one()
    assert stored.note == note


async def test_pass_requires_active_approved_receiver(make_user, likes_service, database) -> None:
    sender = await make_user(4140, name="Sender")
    unverified = await make_user(4141, verify=False, create_profile=False)
    with pytest.raises(VerificationRequired):
        await likes_service.pass_user(sender.id, unverified.id)

    suspended = await make_user(4142, name="Suspended")
    async with database.session_factory() as session:
        async with session.begin():
            row = await session.get(User, suspended.id)
            assert row is not None
            row.account_status = "suspended"
    with pytest.raises(AccountInactive):
        await likes_service.pass_user(sender.id, suspended.id)
