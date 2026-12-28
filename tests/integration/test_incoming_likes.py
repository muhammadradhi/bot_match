from __future__ import annotations

import pytest

from app.core.exceptions import UserBlocked, UsernameRequired


async def test_incoming_likes_queue_fifo_filters_and_pagination(
    make_user,
    likes_service,
    moderation_service,
    auth_service,
) -> None:
    receiver = await make_user(7001, name="Receiver", username="receiver_u")
    senders = [
        await make_user(7002 + index, name=f"S{index}", username=f"sender_{index}")
        for index in range(6)
    ]
    for sender in senders:
        result = await likes_service.like_user(sender.id, receiver.id)
        assert result.new_like is True

    first_page, total = await likes_service.list_incoming_likes(
        receiver.id, limit=2, offset=0
    )
    assert total == 6
    assert [view.sender_user_id for view in first_page] == [
        senders[0].id,
        senders[1].id,
    ]

    second_page, total = await likes_service.list_incoming_likes(
        receiver.id, limit=2, offset=2
    )
    assert total == 6
    assert [view.sender_user_id for view in second_page] == [
        senders[2].id,
        senders[3].id,
    ]

    await likes_service.pass_user(receiver.id, senders[2].id)
    await moderation_service.block_user(receiver.id, senders[3].id)
    mutual = await likes_service.like_user(receiver.id, senders[4].id)
    assert mutual.match_created is True
    await auth_service.update_telegram_username(senders[1].telegram_id, None)

    remaining, total = await likes_service.list_incoming_likes(
        receiver.id, limit=10, offset=0
    )
    assert total == 2
    assert [view.sender_user_id for view in remaining] == [
        senders[0].id,
        senders[5].id,
    ]


async def test_incoming_like_access_control_stale_and_mutual_match(
    make_user,
    likes_service,
) -> None:
    receiver = await make_user(7101, name="Receiver", username="receiver_u")
    other = await make_user(7102, name="Other", username="other_user")
    sender = await make_user(7103, name="Sender", username="sender_user")

    created = await likes_service.like_user(sender.id, receiver.id)
    assert created.new_like is True
    assert created.like_id is not None
    assert created.receiver_telegram_id == receiver.telegram_id
    like_id = created.like_id

    assert await likes_service.get_incoming_like(other.id, like_id) is None
    incoming = await likes_service.get_incoming_like(receiver.id, like_id)
    assert incoming is not None and incoming.sender_user_id == sender.id

    duplicate = await likes_service.like_user(sender.id, receiver.id)
    assert duplicate.new_like is False
    assert duplicate.already_liked is True
    assert duplicate.like_id == like_id

    matched = await likes_service.like_user(receiver.id, sender.id)
    assert matched.match_created is True
    assert matched.match_id is not None
    assert await likes_service.get_incoming_like(receiver.id, like_id) is None
    assert await likes_service.list_incoming_likes(receiver.id, limit=10, offset=0) == (
        [],
        0,
    )


async def test_incoming_like_hidden_after_match_and_unmatch(
    make_user,
    likes_service,
    matching_service,
) -> None:
    receiver = await make_user(7151, name="Receiver", username="receiver_u")
    sender = await make_user(7152, name="Sender", username="sender_user")

    created = await likes_service.like_user(sender.id, receiver.id)
    assert created.like_id is not None
    like_id = created.like_id
    assert await likes_service.get_incoming_like(receiver.id, like_id) is not None

    matched = await likes_service.like_user(receiver.id, sender.id)
    assert matched.match_created is True
    assert matched.match_id is not None
    assert await likes_service.get_incoming_like(receiver.id, like_id) is None
    assert await likes_service.list_incoming_likes(receiver.id, limit=10, offset=0) == (
        [],
        0,
    )

    assert await matching_service.unmatch(receiver.id, matched.match_id) is True
    assert await matching_service.list_matches(receiver.id) == []
    assert await likes_service.get_incoming_like(receiver.id, like_id) is None
    assert await likes_service.list_incoming_likes(receiver.id, limit=10, offset=0) == (
        [],
        0,
    )


async def test_incoming_like_pass_makes_callback_stale(
    make_user,
    likes_service,
) -> None:
    receiver = await make_user(7201, name="Receiver", username="receiver_u")
    sender = await make_user(7202, name="Sender", username="sender_user")
    created = await likes_service.like_user(sender.id, receiver.id)
    assert created.like_id is not None

    assert await likes_service.pass_user(receiver.id, sender.id) is True
    assert await likes_service.get_incoming_like(receiver.id, created.like_id) is None
    views, total = await likes_service.list_incoming_likes(
        receiver.id, limit=10, offset=0
    )
    assert views == [] and total == 0


async def test_incoming_like_block_and_username_requirement(
    make_user,
    likes_service,
    moderation_service,
) -> None:
    receiver = await make_user(7301, name="Receiver", username="receiver_u")
    sender = await make_user(7302, name="Sender", username="sender_user")
    created = await likes_service.like_user(sender.id, receiver.id)
    assert created.like_id is not None

    await moderation_service.block_user(receiver.id, sender.id)
    assert await likes_service.get_incoming_like(receiver.id, created.like_id) is None
    with pytest.raises(UserBlocked):
        await likes_service.like_user(receiver.id, sender.id)

    no_username = await make_user(
        7303, name="NoUser", username=None, create_profile=False
    )
    with pytest.raises(UsernameRequired):
        await likes_service.like_user(no_username.id, receiver.id)
    with pytest.raises(UsernameRequired):
        await likes_service.list_incoming_likes(no_username.id, limit=10, offset=0)


async def test_incoming_like_view_exposes_note(make_user, likes_service) -> None:
    receiver = await make_user(7401, name="Receiver", username="receiver_u")
    with_note = await make_user(7402, name="Note Sender", username="note_sender")
    without_note = await make_user(7403, name="Plain Sender", username="plain_sender")

    created = await likes_service.like_user(
        with_note.id, receiver.id, note="Halo dari note"
    )
    created_plain = await likes_service.like_user(without_note.id, receiver.id)
    assert created.like_id is not None and created_plain.like_id is not None

    incoming = await likes_service.get_incoming_like(receiver.id, created.like_id)
    assert incoming is not None and incoming.note == "Halo dari note"
    plain = await likes_service.get_incoming_like(
        receiver.id, created_plain.like_id
    )
    assert plain is not None and plain.note is None

    views, total = await likes_service.list_incoming_likes(
        receiver.id, limit=10, offset=0
    )
    assert total == 2
    by_id = {view.like_id: view for view in views}
    assert by_id[created.like_id].note == "Halo dari note"
    assert by_id[created_plain.like_id].note is None


async def test_love_back_requires_actual_incoming_like(
    make_user, likes_service, matching_service, database
) -> None:
    from sqlalchemy import func, select

    from app.core.exceptions import ValidationError
    from app.database.models import Like, Match

    sender = await make_user(7501, name="Sender", username="sender_u", preference="dating")
    receiver = await make_user(
        7502, name="Receiver", username="receiver_u", preference="just_friend"
    )
    with pytest.raises(ValidationError):
        await likes_service.like_user(
            receiver.id, sender.id, accept_incoming_like=True
        )

    async with database.session_factory() as session:
        like_count = (await session.execute(select(func.count(Like.id)))).scalar_one()
        match_count = (await session.execute(select(func.count(Match.id)))).scalar_one()
    assert like_count == 0
    assert match_count == 0
    assert await matching_service.list_matches(receiver.id) == []


async def test_love_back_keeps_self_block_and_pass_restrictions(
    make_user, likes_service, moderation_service, matching_service, discovery_service
) -> None:
    from app.core.exceptions import SelfInteraction, UserBlocked, ValidationError

    sender = await make_user(7511, name="Sender", username="sender_u", preference="dating")
    receiver = await make_user(
        7512, name="Receiver", username="receiver_u", preference="just_friend"
    )
    with pytest.raises(SelfInteraction):
        await likes_service.like_user(
            receiver.id, receiver.id, accept_incoming_like=True
        )

    await discovery_service.update_filters(sender.id, preferences=[])
    assert (await likes_service.like_user(sender.id, receiver.id)).new_like is True

    await moderation_service.block_user(receiver.id, sender.id)
    with pytest.raises(UserBlocked):
        await likes_service.like_user(
            receiver.id, sender.id, accept_incoming_like=True
        )
    assert await matching_service.list_matches(receiver.id) == []

    await moderation_service.unblock_user(receiver.id, sender.id)
    assert await likes_service.pass_user(receiver.id, sender.id) is True
    with pytest.raises(ValidationError):
        await likes_service.like_user(
            receiver.id, sender.id, accept_incoming_like=True
        )
    assert await matching_service.list_matches(receiver.id) == []


async def test_concurrent_love_back_across_preferences_creates_one_match(
    make_user, likes_service, matching_service, discovery_service, database
) -> None:
    import asyncio

    from sqlalchemy import func, select

    from app.database.models import Like, Match

    sender = await make_user(7521, name="Sender", username="sender_u", preference="dating")
    receiver = await make_user(
        7522, name="Receiver", username="receiver_u", preference="study_buddy"
    )
    await discovery_service.update_filters(sender.id, preferences=[])
    created = await likes_service.like_user(sender.id, receiver.id)
    assert created.new_like is True

    results = await asyncio.gather(
        likes_service.like_user(receiver.id, sender.id, accept_incoming_like=True),
        likes_service.like_user(receiver.id, sender.id, accept_incoming_like=True),
    )
    assert sum(1 for result in results if result.match_created) == 1
    assert all(result.liked for result in results)

    async with database.session_factory() as session:
        like_count = (await session.execute(select(func.count(Like.id)))).scalar_one()
        match_count = (await session.execute(select(func.count(Match.id)))).scalar_one()
    assert like_count == 2
    assert match_count == 1
    matches = await matching_service.list_matches(receiver.id)
    assert len(matches) == 1 and matches[0].status == "active"
    assert matches[0].other_user_id == sender.id
    assert matches[0].other_username == "sender_u"
    assert matches[0].chat_url == "https://t.me/sender_u"
