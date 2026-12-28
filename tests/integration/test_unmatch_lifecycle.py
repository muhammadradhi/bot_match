from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.core.exceptions import UserBlocked, ValidationError
from app.database.models import Block, Like, Match, Pass


async def _create_active_match(likes_service, alice, bob):
    await likes_service.like_user(alice.id, bob.id, note="Halo dari Alice")
    created = await likes_service.like_user(bob.id, alice.id, note="Halo dari Bob")
    assert created.match_created is True
    assert created.match_id is not None
    return created.match_id


async def test_unmatch_allows_rediscovery_both_directions(
    make_user, likes_service, matching_service, discovery_service, database
) -> None:
    alice = await make_user(9101, name="Alice", username="alice_life")
    bob = await make_user(9102, name="Bob", username="bob_life")
    match_id = await _create_active_match(likes_service, alice, bob)

    assert await matching_service.unmatch(alice.id, match_id) is True
    assert await matching_service.unmatch(alice.id, match_id) is False
    assert await matching_service.list_matches(alice.id) == []
    assert await matching_service.list_matches(bob.id) == []

    detail = await matching_service.get_match_detail(bob.id, match_id)
    assert detail.status == "unmatched"
    assert detail.other_username is None
    assert detail.chat_url is None

    alice_candidate = await discovery_service.get_next_candidate(alice.id)
    assert alice_candidate is not None
    assert alice_candidate.user_id == bob.id
    bob_candidate = await discovery_service.get_next_candidate(bob.id)
    assert bob_candidate is not None
    assert bob_candidate.user_id == alice.id

    async with database.session_factory() as session:
        retained_likes = (
            await session.execute(
                select(Like).where(
                    Like.sender_id.in_([alice.id, bob.id]),
                    Like.receiver_id.in_([alice.id, bob.id]),
                )
            )
        ).scalars().all()
        match = await session.get(Match, match_id)
        blocks = (await session.execute(select(Block))).scalars().all()
        passes = (await session.execute(select(Pass))).scalars().all()
    assert len(retained_likes) == 2
    assert match is not None and match.status == "unmatched"
    assert blocks == []
    assert passes == []


async def test_fresh_like_after_unmatch_notifies_and_appears_in_likes_you(
    make_user, likes_service, matching_service, discovery_service, database
) -> None:
    alice = await make_user(9111, name="Alice", username="alice_fresh")
    bob = await make_user(9112, name="Bob", username="bob_fresh")
    match_id = await _create_active_match(likes_service, alice, bob)
    assert await matching_service.unmatch(alice.id, match_id) is True

    alice_candidate = await discovery_service.get_next_candidate(alice.id)
    assert alice_candidate is not None and alice_candidate.user_id == bob.id

    relike = await likes_service.like_user(alice.id, bob.id, note="Halo lagi Bob")
    assert relike.liked is True
    assert relike.already_liked is False
    assert relike.match_created is False
    assert relike.new_like is True
    assert relike.receiver_telegram_id == bob.telegram_id
    assert relike.like_id is not None

    async with database.session_factory() as session:
        match = await session.get(Match, match_id)
        alice_like = (
            await session.execute(
                select(Like).where(
                    Like.sender_id == alice.id, Like.receiver_id == bob.id
                )
            )
        ).scalar_one()
        like_count = (
            await session.execute(select(func.count(Like.id)))
        ).scalar_one()
    assert match is not None and match.status == "unmatched"
    assert alice_like.id == relike.like_id
    assert alice_like.created_at > match.updated_at
    assert alice_like.note == "Halo lagi Bob"
    assert like_count == 2

    incoming_views, incoming_total = await likes_service.list_incoming_likes(
        bob.id, limit=10, offset=0
    )
    assert incoming_total == 1
    assert [view.sender_user_id for view in incoming_views] == [alice.id]
    assert incoming_views[0].note == "Halo lagi Bob"
    incoming = await likes_service.get_incoming_like(bob.id, relike.like_id)
    assert incoming is not None
    assert incoming.sender_user_id == alice.id

    alice_incoming, alice_total = await likes_service.list_incoming_likes(
        alice.id, limit=10, offset=0
    )
    assert alice_incoming == []
    assert alice_total == 0

    bob_candidate = await discovery_service.get_next_candidate(bob.id)
    assert bob_candidate is not None and bob_candidate.user_id == alice.id

    repeated = await likes_service.like_user(alice.id, bob.id)
    assert repeated.already_liked is True
    assert repeated.new_like is False
    assert await matching_service.list_matches(bob.id) == []
    _, total_after_repeat = await likes_service.list_incoming_likes(
        bob.id, limit=10, offset=0
    )
    assert total_after_repeat == 1


async def test_love_back_after_unmatch_creates_single_active_match_and_reveal(
    make_user, likes_service, matching_service, database
) -> None:
    alice = await make_user(9121, name="Alice", username="alice_rematch")
    bob = await make_user(9122, name="Bob", username="bob_rematch")
    match_id = await _create_active_match(likes_service, alice, bob)
    assert await matching_service.unmatch(alice.id, match_id) is True
    relike = await likes_service.like_user(alice.id, bob.id, note="Coba lagi")
    assert relike.new_like is True and relike.like_id is not None

    incoming = await likes_service.get_incoming_like(bob.id, relike.like_id)
    assert incoming is not None and incoming.sender_user_id == alice.id
    rematch = await likes_service.like_user(
        bob.id, alice.id, accept_incoming_like=True
    )
    assert rematch.match_created is True
    assert rematch.match_id == match_id
    assert rematch.match_status == "active"

    for viewer_id, other_id, other_username, expected_note in (
        (alice.id, bob.id, "bob_rematch", None),
        (bob.id, alice.id, "alice_rematch", "Coba lagi"),
    ):
        matches = await matching_service.list_matches(viewer_id)
        assert len(matches) == 1
        assert matches[0].match_id == match_id
        assert matches[0].status == "active"
        assert matches[0].other_user_id == other_id
        assert matches[0].other_username == other_username
        assert matches[0].chat_url == f"https://t.me/{other_username}"
        assert matches[0].incoming_note == expected_note

    async with database.session_factory() as session:
        match_count = (await session.execute(select(func.count(Match.id)))).scalar_one()
        active_count = (
            await session.execute(
                select(func.count(Match.id)).where(Match.status == "active")
            )
        ).scalar_one()
        like_count = (await session.execute(select(func.count(Like.id)))).scalar_one()
    assert match_count == 1
    assert active_count == 1
    assert like_count == 2

    notification = await matching_service.get_notification_data(match_id)
    assert notification is not None
    assert notification.user_one_username == "alice_rematch"
    assert notification.user_two_username == "bob_rematch"
    assert notification.note_for_user_two == "Coba lagi"

    repeated = await likes_service.like_user(bob.id, alice.id)
    assert repeated.already_liked is True
    assert repeated.match_created is False
    assert len(await matching_service.list_matches(bob.id)) == 1


async def test_reverse_direction_fresh_like_and_love_back_after_unmatch(
    make_user, likes_service, matching_service, discovery_service
) -> None:
    alice = await make_user(9131, name="Alice", username="alice_rev")
    bob = await make_user(9132, name="Bob", username="bob_rev")
    match_id = await _create_active_match(likes_service, alice, bob)
    assert await matching_service.unmatch(bob.id, match_id) is True

    bob_candidate = await discovery_service.get_next_candidate(bob.id)
    assert bob_candidate is not None and bob_candidate.user_id == alice.id
    relike = await likes_service.like_user(bob.id, alice.id)
    assert relike.new_like is True
    assert relike.receiver_telegram_id == alice.telegram_id
    assert relike.like_id is not None

    incoming_views, total = await likes_service.list_incoming_likes(
        alice.id, limit=10, offset=0
    )
    assert total == 1
    assert [view.sender_user_id for view in incoming_views] == [bob.id]
    assert await likes_service.get_incoming_like(alice.id, relike.like_id) is not None

    rematch = await likes_service.like_user(
        alice.id, bob.id, accept_incoming_like=True
    )
    assert rematch.match_created is True
    assert rematch.match_id == match_id
    matches = await matching_service.list_matches(alice.id)
    assert len(matches) == 1 and matches[0].status == "active"


async def test_unmatch_block_unblock_and_rediscovery_semantics(
    make_user, likes_service, matching_service, moderation_service, discovery_service
) -> None:
    alice = await make_user(9141, name="Alice", username="alice_safe")
    bob = await make_user(9142, name="Bob", username="bob_safe")
    match_id = await _create_active_match(likes_service, alice, bob)
    assert await matching_service.unmatch(alice.id, match_id) is True

    assert await moderation_service.block_user(alice.id, bob.id) is True
    assert await discovery_service.get_next_candidate(alice.id) is None
    assert await discovery_service.get_next_candidate(bob.id) is None
    with pytest.raises(UserBlocked):
        await likes_service.like_user(alice.id, bob.id)
    with pytest.raises(UserBlocked):
        await likes_service.like_user(bob.id, alice.id)

    assert await moderation_service.unblock_user(alice.id, bob.id) is True
    alice_candidate = await discovery_service.get_next_candidate(alice.id)
    assert alice_candidate is not None and alice_candidate.user_id == bob.id
    bob_candidate = await discovery_service.get_next_candidate(bob.id)
    assert bob_candidate is not None and bob_candidate.user_id == alice.id

    relike = await likes_service.like_user(alice.id, bob.id)
    assert relike.new_like is True
    assert relike.match_created is False
    assert await matching_service.list_matches(alice.id) == []


async def test_unmatch_preserves_preference_override_and_pass_semantics(
    make_user,
    likes_service,
    matching_service,
    discovery_service,
    moderation_service,
) -> None:
    alice = await make_user(
        9151, name="Alice", username="alice_pref", preference="dating"
    )
    bob = await make_user(
        9152, name="Bob", username="bob_pref", preference="study_buddy"
    )
    await discovery_service.update_filters(alice.id, preferences=[])
    await likes_service.like_user(alice.id, bob.id)
    matched = await likes_service.like_user(
        bob.id, alice.id, accept_incoming_like=True
    )
    assert matched.match_created is True and matched.match_id is not None

    assert await matching_service.unmatch(alice.id, matched.match_id) is True
    relike = await likes_service.like_user(alice.id, bob.id)
    assert relike.new_like is True and relike.like_id is not None
    assert await likes_service.get_incoming_like(bob.id, relike.like_id) is not None

    rematch = await likes_service.like_user(
        bob.id, alice.id, accept_incoming_like=True
    )
    assert rematch.match_created is True
    assert rematch.match_id == matched.match_id
    assert rematch.match_status == "active"

    carol = await make_user(9153, name="Carol", username="carol_pass")
    dave = await make_user(
        9154, name="Dave", username="dave_pass", faculty="Fakultas B"
    )
    await discovery_service.update_filters(
        carol.id, faculties=["Fakultas B"], preferences=[]
    )
    carol_match = await _create_active_match(likes_service, carol, dave)
    assert await matching_service.unmatch(carol.id, carol_match) is True
    assert await likes_service.pass_user(carol.id, dave.id) is True
    assert await discovery_service.get_next_candidate(carol.id) is None
    with pytest.raises(ValidationError):
        await likes_service.like_user(carol.id, dave.id)

    assert await moderation_service.block_user(alice.id, bob.id) is True
    assert await matching_service.unmatch(alice.id, matched.match_id) is False
    assert await matching_service.list_matches(alice.id) == []


async def test_unmatch_isolation_between_pairs(
    make_user, likes_service, matching_service, discovery_service
) -> None:
    alice = await make_user(9161, name="Alice", username="alice_iso")
    bob = await make_user(9162, name="Bob", username="bob_iso")
    carol = await make_user(
        9163, name="Carol", username="carol_iso", faculty="Fakultas B"
    )
    dave = await make_user(
        9164, name="Dave", username="dave_iso", faculty="Fakultas B"
    )

    ab_match = await _create_active_match(likes_service, alice, bob)
    cd_match = await _create_active_match(likes_service, carol, dave)
    assert await matching_service.unmatch(alice.id, ab_match) is True
    alice_relike = await likes_service.like_user(alice.id, bob.id)
    assert alice_relike.new_like is True

    await discovery_service.update_filters(bob.id, faculties=["Fakultas A"])
    bob_candidate = await discovery_service.get_next_candidate(bob.id)
    assert bob_candidate is not None and bob_candidate.user_id == alice.id

    carol_matches = await matching_service.list_matches(carol.id)
    dave_matches = await matching_service.list_matches(dave.id)
    assert len(carol_matches) == 1
    assert len(dave_matches) == 1
    assert carol_matches[0].match_id == cd_match
    assert carol_matches[0].status == "active"
    assert dave_matches[0].status == "active"
    assert carol_matches[0].chat_url == "https://t.me/dave_iso"
    assert dave_matches[0].chat_url == "https://t.me/carol_iso"
    notification = await matching_service.get_notification_data(cd_match)
    assert notification is not None
    assert notification.user_one_username == "carol_iso"
    assert notification.user_two_username == "dave_iso"
    assert await matching_service.get_notification_data(ab_match) is None

    carol_incoming, carol_total = await likes_service.list_incoming_likes(
        carol.id, limit=10, offset=0
    )
    dave_incoming, dave_total = await likes_service.list_incoming_likes(
        dave.id, limit=10, offset=0
    )
    assert carol_incoming == [] and carol_total == 0
    assert dave_incoming == [] and dave_total == 0


@pytest.mark.parametrize("unmatcher_role", ["alice", "bob"])
async def test_unmatch_is_symmetric_for_discovery_like_and_rematch(
    make_user,
    likes_service,
    matching_service,
    discovery_service,
    database,
    unmatcher_role: str,
) -> None:
    alice = await make_user(9201, name="Alice", username="alice_sym")
    bob = await make_user(9202, name="Bob", username="bob_sym")
    match_id = await _create_active_match(likes_service, alice, bob)
    unmatcher = alice if unmatcher_role == "alice" else bob

    assert await matching_service.unmatch(unmatcher.id, match_id) is True

    alice_candidate = await discovery_service.get_next_candidate(alice.id)
    assert alice_candidate is not None and alice_candidate.user_id == bob.id
    bob_candidate = await discovery_service.get_next_candidate(bob.id)
    assert bob_candidate is not None and bob_candidate.user_id == alice.id

    async with database.session_factory() as session:
        assert (await session.execute(select(func.count(Pass.id)))).scalar_one() == 0
        assert (await session.execute(select(func.count(Block.id)))).scalar_one() == 0

    alice_relike = await likes_service.like_user(alice.id, bob.id, note="Halo lagi")
    assert alice_relike.liked is True
    assert alice_relike.already_liked is False
    assert alice_relike.match_created is False
    assert alice_relike.new_like is True
    assert alice_relike.receiver_telegram_id == bob.telegram_id
    incoming_views, incoming_total = await likes_service.list_incoming_likes(
        bob.id, limit=10, offset=0
    )
    assert incoming_total == 1
    assert [view.sender_user_id for view in incoming_views] == [alice.id]

    bob_relike = await likes_service.like_user(bob.id, alice.id)
    assert bob_relike.liked is True
    assert bob_relike.match_created is True
    assert bob_relike.match_id == match_id
    assert bob_relike.match_status == "active"

    alice_matches = await matching_service.list_matches(alice.id)
    bob_matches = await matching_service.list_matches(bob.id)
    assert len(alice_matches) == 1 and alice_matches[0].match_id == match_id
    assert len(bob_matches) == 1 and bob_matches[0].match_id == match_id
    assert alice_matches[0].chat_url == "https://t.me/bob_sym"
    assert bob_matches[0].chat_url == "https://t.me/alice_sym"


async def test_unmatch_preserves_block_and_pass_exclusions(
    make_user, likes_service, matching_service, moderation_service, discovery_service
) -> None:
    alice = await make_user(9211, name="Alice", username="alice_excl")
    bob = await make_user(9212, name="Bob", username="bob_excl")
    match_id = await _create_active_match(likes_service, alice, bob)
    assert await matching_service.unmatch(bob.id, match_id) is True

    assert await likes_service.pass_user(bob.id, alice.id) is True
    assert await discovery_service.get_next_candidate(bob.id) is None
    alice_candidate = await discovery_service.get_next_candidate(alice.id)
    assert alice_candidate is not None and alice_candidate.user_id == bob.id
    with pytest.raises(ValidationError):
        await likes_service.like_user(bob.id, alice.id)

    assert await moderation_service.block_user(alice.id, bob.id) is True
    with pytest.raises(UserBlocked):
        await likes_service.like_user(alice.id, bob.id)


async def test_unmatched_match_does_not_unblock_unrelated_liked_candidate(
    make_user, likes_service, matching_service, discovery_service
) -> None:
    alice = await make_user(9221, name="Alice", username="alice_pair")
    bob = await make_user(9222, name="Bob", username="bob_pair")
    carol = await make_user(
        9223, name="Carol", username="carol_pair", faculty="Fakultas B"
    )
    await discovery_service.update_filters(alice.id, faculties=["Fakultas B"])
    await likes_service.like_user(alice.id, carol.id)
    ab_match_id = await _create_active_match(likes_service, alice, bob)
    assert await matching_service.unmatch(alice.id, ab_match_id) is True

    assert await discovery_service.get_next_candidate(alice.id) is None


async def test_repeated_unmatch_rematch_lifecycle_rediscovers_both_users(
    make_user, likes_service, matching_service, discovery_service, database
) -> None:
    alice = await make_user(9231, name="Alice", username="alice_cycle")
    bob = await make_user(9232, name="Bob", username="bob_cycle")
    match_id = await _create_active_match(likes_service, alice, bob)

    for unmatcher in (alice, bob):
        assert await matching_service.unmatch(unmatcher.id, match_id) is True
        assert await matching_service.list_matches(alice.id) == []
        assert await matching_service.list_matches(bob.id) == []
        detail = await matching_service.get_match_detail(alice.id, match_id)
        assert detail.status == "unmatched"
        assert detail.chat_url is None
        assert detail.other_username is None

        alice_candidate = await discovery_service.get_next_candidate(alice.id)
        assert alice_candidate is not None and alice_candidate.user_id == bob.id
        bob_candidate = await discovery_service.get_next_candidate(bob.id)
        assert bob_candidate is not None and bob_candidate.user_id == alice.id

        first_like = await likes_service.like_user(alice.id, bob.id)
        assert first_like.match_created is False
        second_like = await likes_service.like_user(bob.id, alice.id)
        assert second_like.match_created is True
        assert second_like.match_id == match_id

        async with database.session_factory() as session:
            match_total = (
                await session.execute(select(func.count(Match.id)))
            ).scalar_one()
            active_total = (
                await session.execute(
                    select(func.count(Match.id)).where(Match.status == "active")
                )
            ).scalar_one()
        assert match_total == 1
        assert active_total == 1
        alice_match = await matching_service.get_match_detail(alice.id, match_id)
        bob_match = await matching_service.get_match_detail(bob.id, match_id)
        assert alice_match.status == "active"
        assert bob_match.status == "active"
        assert alice_match.chat_url == "https://t.me/bob_cycle"
        assert bob_match.chat_url == "https://t.me/alice_cycle"

    assert await matching_service.unmatch(alice.id, match_id) is True
    alice_candidate = await discovery_service.get_next_candidate(alice.id)
    assert alice_candidate is not None and alice_candidate.user_id == bob.id
    bob_candidate = await discovery_service.get_next_candidate(bob.id)
    assert bob_candidate is not None and bob_candidate.user_id == alice.id
    assert await matching_service.list_matches(alice.id) == []
    assert await matching_service.list_matches(bob.id) == []


async def test_unmatch_respects_effective_preference_filters(
    make_user, likes_service, matching_service, discovery_service
) -> None:
    alice = await make_user(
        9241, name="Alice", username="alice_filter", preference="just_friend"
    )
    bob = await make_user(
        9242, name="Bob", username="bob_filter", preference="study_buddy"
    )
    await discovery_service.update_filters(bob.id, preferences=[])
    assert (await likes_service.like_user(bob.id, alice.id)).new_like is True
    matched = await likes_service.like_user(
        alice.id, bob.id, accept_incoming_like=True
    )
    assert matched.match_created is True and matched.match_id is not None

    assert await matching_service.unmatch(alice.id, matched.match_id) is True

    assert await discovery_service.get_next_candidate(alice.id) is None
    bob_candidate = await discovery_service.get_next_candidate(bob.id)
    assert bob_candidate is not None and bob_candidate.user_id == alice.id

    await discovery_service.update_filters(alice.id, preferences=[])
    alice_candidate = await discovery_service.get_next_candidate(alice.id)
    assert alice_candidate is not None and alice_candidate.user_id == bob.id
