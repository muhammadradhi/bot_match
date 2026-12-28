from __future__ import annotations

from tests.conftest import (
    BotHarness,
    _assert_no_internal_error,
    _reply_labels,
)


async def test_unmatch_rediscovery_like_notification_and_love_back(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(
        9651, name="Alice", photo_file_id="photo-alice", username="alice_flow"
    )
    bob = await make_user(
        9652, name="Bob", photo_file_id="photo-bob", username="bob_flow"
    )
    harness.usernames[alice.telegram_id] = "alice_flow"
    harness.usernames[bob.telegram_id] = "bob_flow"
    harness.clear()

    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")
    await harness.click(bob.telegram_id, f"disc:like:{alice.id}")
    matches = await harness.services.matching_service.list_matches(alice.id)
    assert len(matches) == 1
    match_id = matches[0].match_id

    harness.clear()
    await harness.click(alice.telegram_id, "menu:matches")
    await harness.send_message(alice.telegram_id, "1")
    await harness.send_message(alice.telegram_id, "💔 Unmatch")
    await harness.send_message(alice.telegram_id, "Ya, Unmatch")
    _assert_no_internal_error(harness)
    assert await harness.services.matching_service.list_matches(alice.id) == []
    assert (
        await harness.services.matching_service.get_match_detail(alice.id, match_id)
    ).status == "unmatched"

    harness.clear()
    await harness.click(alice.telegram_id, "menu:discover")
    assert harness.photos and harness.photos[-1].photo == "photo-bob"
    harness.clear()
    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")
    _assert_no_internal_error(harness)

    bob_prompts = [
        message
        for message in harness.messages
        if int(message.chat_id) == bob.telegram_id
        and "Ada yang Like kamu nih!" in (message.text or "")
    ]
    assert len(bob_prompts) == 1
    assert "Alice" not in (bob_prompts[0].text or "")
    assert _reply_labels(bob_prompts[0]) == ["💗 Mau lihat", "🙈 Ngga dulu"]

    incoming_views, incoming_total = (
        await harness.services.likes_service.list_incoming_likes(
            bob.id, limit=10, offset=0
        )
    )
    assert incoming_total == 1
    assert [view.sender_user_id for view in incoming_views] == [alice.id]

    harness.clear()
    await harness.send_message(bob.telegram_id, "💗 Mau lihat")
    _assert_no_internal_error(harness)
    assert len(harness.photos) == 1
    assert "Profil Like Masuk" in (harness.photos[0].caption or "")
    assert "Alice" in (harness.photos[0].caption or "")

    harness.clear()
    await harness.send_message(bob.telegram_id, "💗 Love")
    _assert_no_internal_error(harness)
    matches = await harness.services.matching_service.list_matches(bob.id)
    assert len(matches) == 1
    assert matches[0].status == "active"
    assert matches[0].match_id == match_id
    assert matches[0].other_user_id == alice.id
    match_notifications = [
        photo for photo in harness.photos if "It's a Match!" in (photo.caption or "")
    ]
    assert {int(photo.chat_id) for photo in match_notifications} == {
        alice.telegram_id,
        bob.telegram_id,
    }
