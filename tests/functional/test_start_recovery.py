"""Regression tests for fresh account recovery and Start versus /start."""

from __future__ import annotations

from aiogram.fsm.storage.base import StorageKey
from aiogram.methods import SendMessage, SendPhoto

from app.bot.states.registration import MenuStates
from tests.conftest import _all_sent_text, _assert_no_internal_error, _reply_labels
from tests.functional.test_bot_flows import (
    _approve_latest,
    _fill_profile_wizard,
    _submit_pending_campus_outfit,
)


def _verification_intro_shown(messages: list[SendMessage | SendPhoto]) -> None:
    last = messages[-1]
    assert "Campus Outfit" in last.text
    assert _reply_labels(last) == ["Saya Setuju", "Batal"]


async def test_start_button_runs_same_entry_flow_as_slash_start(harness) -> None:
    chat_id = 401
    await harness.send_message(chat_id, "/start", username="StartUser")
    _verification_intro_shown(harness.messages)
    harness.clear()

    await harness.send_message(chat_id, "Batal", username="StartUser")
    _assert_no_internal_error(harness)

    await harness.send_message(chat_id, "Start", username="StartUser")
    _verification_intro_shown(harness.messages)
    assert "belum terverifikasi" not in _all_sent_text(harness)


async def test_start_button_after_cancel_does_not_loop(harness) -> None:
    chat_id = 402
    await harness.send_message(chat_id, "/start", username="Noloop")
    _verification_intro_shown(harness.messages)
    harness.clear()

    await harness.send_message(chat_id, "Batal", username="Noloop")
    _assert_no_internal_error(harness)

    for _ in range(2):
        await harness.send_message(chat_id, "Start", username="Noloop")
        _verification_intro_shown(harness.messages)
        assert "belum terverifikasi" not in _all_sent_text(harness)
        await harness.send_message(chat_id, "Batal", username="Noloop")
        _assert_no_internal_error(harness)
        harness.clear()


async def test_start_button_after_pending_shows_status_not_new_submission(
    harness,
) -> None:
    chat_id = 403
    user, verification = await _submit_pending_campus_outfit(harness, chat_id)
    assert verification is not None
    assert verification.status == "PENDING_REVIEW"
    harness.clear()

    await harness.send_message(chat_id, "Start", username="PendingUser")
    all_text = _all_sent_text(harness)
    assert "Status Verifikasi" in harness.messages[-1].text or "Sedang diperiksa" in all_text
    assert len(list(harness.services.storage._root.iterdir())) == 1
    status = await harness.services.verification_service.get_status(user.id)
    assert status is not None and status.status == "PENDING_REVIEW"


async def test_start_button_after_delete_starts_fresh_registration(harness) -> None:
    chat_id = 404
    user, _ = await _submit_pending_campus_outfit(harness, chat_id)
    old_id = user.id
    await _approve_latest(harness, user.id)
    await _fill_profile_wizard(harness, chat_id)

    harness.clear()
    await harness.click(chat_id, "menu:settings")
    await harness.click(chat_id, "settings:delete_confirm")
    _assert_no_internal_error(harness)
    assert await harness.services.auth_service.get_user_by_telegram_id(chat_id) is None
    deleted_message = harness.messages[-1]
    assert "Buat Akun Baru" in deleted_message.text
    assert "Nanti Saja" in deleted_message.text

    harness.clear()
    await harness.send_message(chat_id, "Buat Akun Baru", username="FreshAgain")
    _verification_intro_shown(harness.messages)
    new_user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert new_user is not None
    assert new_user.id != old_id
    assert new_user.telegram_username == "freshagain"
    assert await harness.services.profile_service.get_profile(new_user.id) is None
    assert "OTP" not in _all_sent_text(harness)


async def test_start_button_after_delete_then_later_allows_fresh_start(
    harness,
) -> None:
    chat_id = 405
    user, _ = await _submit_pending_campus_outfit(harness, chat_id)
    old_id = user.id
    await _approve_latest(harness, user.id)

    harness.clear()
    await harness.click(chat_id, "settings:delete_confirm")
    assert await harness.services.auth_service.get_user_by_telegram_id(chat_id) is None

    harness.clear()
    await harness.send_message(chat_id, "Nanti Saja", username="LaterUser")
    assert "/start" in harness.messages[-1].text
    assert "Campus Outfit" not in harness.messages[-1].text
    assert not any("Kirim foto" in (m.text or "") for m in harness.messages)
    _assert_no_internal_error(harness)

    harness.clear()
    await harness.send_message(chat_id, "/start", username="LaterFresh")
    _verification_intro_shown(harness.messages)
    later_user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert later_user is not None and later_user.id != old_id


async def test_unregistered_start_shows_verification_intro(harness) -> None:
    chat_id = 406
    await harness.send_message(chat_id, "/start", username="BrandNew")
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None
    assert user.email is None and user.email_verified is False
    _verification_intro_shown(harness.messages)
    assert "OTP" not in _all_sent_text(harness)


async def test_wizard_menu_utama_not_treated_as_name_input(harness, make_user) -> None:
    chat_id = 407
    await make_user(chat_id, verify=True, create_profile=False, username="WizardNav")
    harness.clear()
    await harness.send_message(chat_id, "/start", username="WizardNav")
    assert "Kirim foto profil" in harness.messages[-1].text
    harness.clear()
    await harness.send_photo(chat_id, "photo-wizard-nav")
    assert "Pilih gender kamu:" in harness.messages[-1].text
    harness.clear()
    await harness.send_message(chat_id, "Laki-laki", username="WizardNav")
    assert "nama" in harness.messages[-1].text.lower()
    harness.clear()
    await harness.send_message(chat_id, "Menu Utama", username="WizardNav")
    assert any("Menu Utama" in m.text for m in harness.messages)
    key = StorageKey(bot_id=harness.bot.id, chat_id=chat_id, user_id=chat_id)
    state = await harness.dispatcher.storage.get_state(key)
    assert state == MenuStates.main.state


async def test_verification_consent_required_before_photo(harness) -> None:
    chat_id = 408
    await harness.send_message(chat_id, "/start", username="ConsentUser")
    _verification_intro_shown(harness.messages)
    harness.clear()

    await harness.send_photo(chat_id, "campus-outfit-photo", username="ConsentUser")
    all_text = _all_sent_text(harness).lower()
    assert "saya setuju" in all_text or "persetujuan" in all_text
    from app.modules.verification.repository import VerificationRepository

    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    async with harness.services.database.session_factory() as session:
        assert await VerificationRepository(session).get_latest(user.id) is None

    await harness.send_message(chat_id, "Saya Setuju", username="ConsentUser")
    assert "foto Campus Outfit" in harness.messages[-1].text
    harness.clear()
    await harness.send_photo(chat_id, "campus-outfit-photo", username="ConsentUser")
    _assert_no_internal_error(harness)
    async with harness.services.database.session_factory() as session:
        verification = await VerificationRepository(session).get_latest(user.id)
    assert verification is not None
    assert verification.status == "PENDING_REVIEW"
