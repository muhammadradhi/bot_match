from __future__ import annotations

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.methods import (
    DeleteMessage,
    SendMessage,
    SendPhoto,
)
from aiogram.types import (
    ReplyKeyboardRemove,
)

from app.core.exceptions import VerificationRequired
from app.modules.verification.repository import VerificationRepository
from tests.conftest import (
    ADMIN_TELEGRAM_ID,
    BotHarness,
    FakeSession,
    _all_sent_text,
    _assert_no_internal_error,
    _inline_buttons,
    _reply_labels,
)

pytestmark = pytest.mark.asyncio


async def _latest_verification(harness: BotHarness, user_id: int):
    async with harness.services.database.session_factory() as session:
        return await VerificationRepository(session).get_latest(user_id)


async def _has_remove_keyboard(request: SendMessage | SendPhoto) -> bool:
    return isinstance(getattr(request, "reply_markup", None), ReplyKeyboardRemove)


async def _submit_pending_campus_outfit(
    harness: BotHarness, chat_id: int, *, username: str | None = None
):
    resolved_username = username or f"user{chat_id}"
    await harness.send_message(chat_id, "/start", username=resolved_username)
    await harness.send_message(chat_id, "Saya Setuju", username=resolved_username)
    await harness.send_photo(chat_id, "campus-outfit-photo", username=resolved_username)
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None
    verification = await _latest_verification(harness, user.id)
    assert verification is not None
    assert verification.status == "PENDING_REVIEW"
    return user, verification


async def _approve_latest(harness: BotHarness, user_id: int) -> None:
    pending = await harness.services.admin_service.list_pending_campus_outfit(ADMIN_TELEGRAM_ID)
    target = next(item for item in pending if item.user_id == user_id)
    await harness.services.admin_service.decide_campus_outfit(
        ADMIN_TELEGRAM_ID, target.verification_id, approve=True
    )


async def _fill_profile_wizard(
    harness: BotHarness,
    chat_id: int,
    *,
    photo: str = "photo-profile",
    description: str | None = "Halo, saya Budi.",
    preference: str = "Dating",
) -> None:
    await harness.send_photo(chat_id, photo)
    assert "gender" in harness.messages[-1].text.lower()
    await harness.send_message(chat_id, "Laki-laki")
    assert "nama" in harness.messages[-1].text.lower()
    await harness.send_message(chat_id, "  Budi   Santoso  ")
    assert "angkatan" in harness.messages[-1].text.lower()
    await harness.send_message(chat_id, "2023")
    assert "fakultas" in harness.messages[-1].text.lower()
    await harness.send_message(chat_id, "Fakultas A")
    assert "deskripsi" in harness.messages[-1].text.lower()
    await harness.send_message(chat_id, description if description is not None else "Lewati")
    assert "preferensi" in harness.messages[-1].text.lower()
    await harness.send_message(chat_id, preference)


async def test_campus_outfit_consent_submission_pending_and_status(harness: BotHarness) -> None:
    chat_id = 501
    await harness.send_message(chat_id, "/start", username="Fresh_User")
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None
    assert user.telegram_username == "fresh_user"
    assert user.email is None and user.email_verified is False
    assert "Campus Outfit" in harness.messages[-1].text
    assert set(_reply_labels(harness.messages[-1])) == {"Saya Setuju", "Batal"}

    await harness.send_message(chat_id, "Tidak setuju")
    verification = await _latest_verification(harness, user.id)
    assert verification is None
    assert "Setuju" in harness.messages[-1].text

    await harness.send_message(chat_id, "Saya Setuju")
    assert "foto Campus Outfit" in harness.messages[-1].text
    assert _reply_labels(harness.messages[-1]) == ["Batal"]

    harness.clear()
    await harness.send_photo(chat_id, "campus-outfit-photo")
    _assert_no_internal_error(harness)
    verification = await _latest_verification(harness, user.id)
    assert verification is not None
    assert verification.status == "PENDING_REVIEW"
    assert verification.consent_at is not None
    assert verification.storage_key is not None
    assert (harness.services.storage._root / verification.storage_key).exists()
    assert any("sedang diperiksa" in m.text.lower() for m in harness.messages)
    assert _reply_labels(harness.messages[-1]) == ["Cek Status"]
    assert _inline_buttons(harness.messages[-1]) == []
    status = await harness.services.verification_service.get_status(user.id)
    assert status is not None and status.status == "PENDING_REVIEW"

    harness.clear()
    await harness.send_message(chat_id, "/start")
    assert "Status Verifikasi" in harness.messages[-1].text
    assert "Sedang diperiksa" in harness.messages[-1].text
    assert _reply_labels(harness.messages[-1]) == ["Cek Status", "Menu Utama"]
    assert _inline_buttons(harness.messages[-1]) == []

    harness.clear()
    await harness.send_message(chat_id, "Cek Status")
    assert any("Sedang diperiksa" in m.text for m in harness.messages)
    assert _reply_labels(harness.messages[-1]) == ["Cek Status", "Menu Utama"]
    assert _inline_buttons(harness.messages[-1]) == []
    assert len(list(harness.services.storage._root.iterdir())) == 1


async def test_campus_outfit_approval_profile_wizard_optional_description_and_preview_edit(
    harness: BotHarness, settings
) -> None:
    chat_id = 502
    user, verification = await _submit_pending_campus_outfit(harness, chat_id)
    evidence_key = verification.storage_key
    assert evidence_key is not None

    await _approve_latest(harness, user.id)
    stored = await _latest_verification(harness, user.id)
    assert stored is not None and stored.status == "APPROVED"
    assert stored.storage_key is None
    assert not (harness.services.storage._root / evidence_key).exists()

    harness.clear()
    await harness.send_message(chat_id, "/start")
    assert "Lengkapi Profil" in harness.messages[-1].text
    assert "Batal" in _reply_labels(harness.messages[-1])

    await _fill_profile_wizard(harness, chat_id, description=None)
    assert harness.photos
    preview = harness.photos[-1]
    assert "Preview Profil" in (preview.caption or "")
    assert "Budi Santoso" in (preview.caption or "")
    assert "Halo, saya Budi." not in (preview.caption or "")

    await harness.click(chat_id, "wz:pick")
    assert any("Pilih data" in m.text for m in harness.messages)
    await harness.click(chat_id, "wz:goto:name")
    assert "nama" in harness.messages[-1].text.lower()
    await harness.send_message(chat_id, "Budi Baru")
    assert harness.photos
    assert "Budi Baru" in (harness.photos[-1].caption or "")

    harness.clear()
    await harness.click(chat_id, "wz:confirm")
    _assert_no_internal_error(harness)
    profile = await harness.services.profile_service.get_profile(user.id)
    assert profile is not None
    assert profile.photo_file_id == "photo-profile"
    assert profile.gender == "M"
    assert profile.name == "Budi Baru"
    assert profile.academic_year == 2023
    assert profile.faculty == settings.faculties[0]
    assert profile.description is None
    assert profile.preference == "dating"
    assert any("berhasil dibuat" in m.text for m in harness.messages)
    assert any("Menu Utama" in m.text for m in harness.messages)


async def test_wizard_preview_uses_single_reply_keyboard(
    harness: BotHarness, make_user
) -> None:
    wizard = await make_user(
        9901,
        name="Wizard",
        verify=True,
        create_profile=False,
        username="wizard_preview",
    )
    harness.clear()
    await harness.click(wizard.telegram_id, "menu:profile")
    await _fill_profile_wizard(harness, wizard.telegram_id)

    preview = harness.photos[-1]
    assert "Preview Profil" in (preview.caption or "")
    assert "Cek kembali profil kamu sebelum disimpan." in (preview.caption or "")
    assert _inline_buttons(preview) == []
    assert _reply_labels(preview) == ["Simpan Profil", "Ubah Data", "Batal"]
    assert not any(
        "Ringkasan pilihan profil" in (m.text or "") for m in harness.messages
    )

    harness.clear()
    await harness.send_message(wizard.telegram_id, "Ubah Data")
    assert "Pilih data" in (harness.messages[-1].text or "")
    assert "Kembali ke Preview" in _reply_labels(harness.messages[-1])
    await harness.send_message(wizard.telegram_id, "Kembali ke Preview")
    assert _reply_labels(harness.photos[-1]) == [
        "Simpan Profil",
        "Ubah Data",
        "Batal",
    ]

    harness.clear()
    await harness.send_message(wizard.telegram_id, "Simpan Profil")
    _assert_no_internal_error(harness)
    profile = await harness.services.profile_service.get_profile(wizard.id)
    assert profile is not None and profile.name == "Budi Santoso"
    assert _reply_labels(harness.messages[-1]) == [
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
    ]


async def test_rejected_campus_outfit_shows_reason_and_allows_resubmission(
    harness: BotHarness,
) -> None:
    chat_id = 503
    user, first = await _submit_pending_campus_outfit(harness, chat_id)
    first_key = first.storage_key
    assert first_key is not None
    pending = await harness.services.admin_service.list_pending_campus_outfit(ADMIN_TELEGRAM_ID)
    await harness.services.admin_service.decide_campus_outfit(
        ADMIN_TELEGRAM_ID,
        pending[0].verification_id,
        approve=False,
        reason="Foto terlalu buram",
    )
    assert not (harness.services.storage._root / first_key).exists()

    harness.clear()
    await harness.send_message(chat_id, "/status")
    assert "Ditolak" in harness.messages[-1].text
    assert "Foto terlalu buram" in harness.messages[-1].text
    assert _reply_labels(harness.messages[-1]) == ["Ajukan Ulang", "Menu Utama"]
    assert _inline_buttons(harness.messages[-1]) == []

    with pytest.raises(VerificationRequired):
        await harness.services.profile_service.create_profile(
            user.id,
            {
                "photo_file_id": "p",
                "gender": "M",
                "name": "Tidak Boleh",
                "academic_year": 2023,
                "faculty": "Fakultas A",
                "description": None,
                "preference": "dating",
            },
        )

    await harness.send_message(chat_id, "Ajukan Ulang")
    assert "Campus Outfit" in harness.messages[-1].text
    await harness.send_message(chat_id, "Saya Setuju")
    await harness.send_photo(chat_id, "campus-outfit-photo-2")
    second = await _latest_verification(harness, user.id)
    assert second is not None
    assert second.id != first.id
    assert second.status == "PENDING_REVIEW"
    assert len(list(harness.services.storage._root.iterdir())) == 1


async def test_unverified_user_cannot_bypass_profile_wizard(
    harness: BotHarness, database
) -> None:
    from aiogram.fsm.storage.base import StorageKey

    from app.bot.states.registration import ProfileWizardStates

    chat_id = 504
    await harness.send_message(chat_id, "/start", username="Bypass_User")
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None
    await _latest_verification(harness, user.id)
    assert await _latest_verification(harness, user.id) is None

    key = StorageKey(bot_id=harness.bot.id, chat_id=chat_id, user_id=chat_id)
    await harness.dispatcher.storage.set_state(key, ProfileWizardStates.waiting_photo)
    await harness.dispatcher.storage.set_data(
        key,
        {
            "photo_file_id": "photo-id",
            "gender": "M",
            "name": "Bypass",
            "academic_year": 2023,
            "faculty": "Fakultas A",
            "description": "Coba bypass",
            "preference": "dating",
        },
    )
    harness.clear()
    await harness.click(chat_id, "wz:confirm")
    assert any(
        "belum terverifikasi" in (answer.text or "")
        for answer in harness.callback_answers
    )
    assert await harness.services.profile_service.get_profile(user.id) is None
    _assert_no_internal_error(harness)


async def test_profile_edit_flow_settings_toggle_and_reply_keyboards(
    harness: BotHarness, make_user
) -> None:
    chat_id = 505
    user = await make_user(chat_id, name="Awal", description="Lama")
    harness.clear()

    await harness.click(chat_id, "menu:profile")
    assert harness.photos and "Profil Kamu" in (harness.photos[-1].caption or "")
    assert _reply_labels(harness.photos[-1]) == ["1", "2", "3"]
    assert "1. Edit Profil" in (harness.photos[-1].caption or "")
    assert "2. Cari Profil" in (harness.photos[-1].caption or "")
    assert "3. Menu Utama" in (harness.photos[-1].caption or "")

    await harness.click(chat_id, "profile:edit")
    assert any("Edit Profil" in m.text for m in harness.messages)

    await harness.click(chat_id, "edit:name")
    assert "Batal" in _reply_labels(harness.messages[-1])
    await harness.send_message(chat_id, "Nama Baru")
    profile = await harness.services.profile_service.get_profile(user.id)
    assert profile is not None and profile.name == "Nama Baru"
    assert any("Ringkasan perubahan: Nama: Nama Baru" in m.text for m in harness.messages)

    await harness.click(chat_id, "edit:gender")
    assert {"Laki-laki", "Perempuan"} <= set(_reply_labels(harness.messages[-1]))
    await harness.send_message(chat_id, "Bukan gender")
    assert "tombol" in harness.messages[-1].text.lower()
    await harness.send_message(chat_id, "Perempuan")
    profile = await harness.services.profile_service.get_profile(user.id)
    assert profile is not None and profile.gender == "F"

    await harness.click(chat_id, "edit:description")
    assert "Hapus Deskripsi" in _reply_labels(harness.messages[-1])
    await harness.send_message(chat_id, "Hapus Deskripsi")
    profile = await harness.services.profile_service.get_profile(user.id)
    assert profile is not None and profile.description is None
    assert profile.name == "Nama Baru"

    await harness.click(chat_id, "edit:description")
    await harness.send_message(chat_id, "Deskripsi baru")
    profile = await harness.services.profile_service.get_profile(user.id)
    assert profile is not None and profile.description == "Deskripsi baru"

    await harness.click(chat_id, "edit:preference")
    await harness.send_message(chat_id, "Study Buddy")
    profile = await harness.services.profile_service.get_profile(user.id)
    assert profile is not None and profile.preference == "study_buddy"

    harness.clear()
    await harness.click(chat_id, "menu:settings")
    settings_screen = harness.messages[-1]
    assert "Aktif" in settings_screen.text
    assert _reply_labels(settings_screen) == ["1", "2", "3"]
    assert _inline_buttons(settings_screen) == []
    await harness.click(chat_id, "settings:toggle_discovery")
    assert "Nonaktif" in harness.messages[-1].text
    updated = await harness.services.auth_service.get_user_by_id(user.id)
    assert updated is not None and updated.discovery_enabled is False

    harness.clear()
    await harness.send_message(chat_id, "1")
    settings_screen = harness.messages[-1]
    assert "Aktif" in settings_screen.text
    assert _reply_labels(settings_screen) == ["1", "2", "3"]
    updated = await harness.services.auth_service.get_user_by_id(user.id)
    assert updated is not None and updated.discovery_enabled is True

    harness.clear()
    await harness.send_message(chat_id, "2")
    confirmation = harness.messages[-1]
    assert _reply_labels(confirmation) == ["Ya, Hapus Akun", "Batal"]
    assert _inline_buttons(confirmation) == []
    assert not any(
        isinstance(getattr(message, "reply_markup", None), ReplyKeyboardRemove)
        for message in harness.messages
    )

    harness.clear()
    await harness.send_message(chat_id, "Batal")
    assert "Pengaturan" in harness.messages[-1].text
    assert _reply_labels(harness.messages[-1]) == ["1", "2", "3"]
    assert await harness.services.auth_service.get_user_by_telegram_id(chat_id) is not None
    _assert_no_internal_error(harness)


async def test_discovery_filters_menu_reply_keyboard_and_reset(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(
        520, name="Alice", preference="dating", photo_file_id="photo-alice"
    )
    bob = await make_user(
        521,
        name="Bob",
        gender="M",
        preference="dating",
        academic_year=2023,
        faculty="Fakultas A",
        photo_file_id="photo-bob",
    )
    carol = await make_user(
        522,
        name="Carol",
        gender="F",
        preference="study_buddy",
        academic_year=2024,
        faculty="Fakultas B",
        photo_file_id="photo-carol",
    )
    assert bob.id and carol.id and alice.id
    harness.clear()

    await harness.click(alice.telegram_id, "menu:filters")
    summary = harness.messages[-1]
    assert "Fakultas: Semua Fakultas" in summary.text
    assert "Preferensi: Dating" in summary.text
    labels = _reply_labels(summary)
    assert {
        "1",
        "2",
        "3",
        "4",
        "Reset Filter",
        "Mulai Cari",
        "Menu Utama",
    } <= set(labels)
    assert _inline_buttons(summary) == []

    await harness.send_message(alice.telegram_id, "4")
    labels = set(_reply_labels(harness.messages[-1]))
    assert {
        "Dating",
        "Just Friend",
        "Study Buddy",
        "Semua Preferensi",
        "Selesai",
        "Kembali",
    } <= labels
    await harness.send_message(alice.telegram_id, "Study Buddy")
    assert "Dating, Study Buddy" in harness.messages[-1].text
    await harness.send_message(alice.telegram_id, "Dating")
    assert "Study Buddy" in harness.messages[-1].text
    assert "Dating, Study Buddy" not in harness.messages[-1].text
    await harness.send_message(alice.telegram_id, "Selesai")
    assert "Filter pencarian disimpan." in harness.messages[-2].text
    summary = harness.messages[-1]
    assert "Preferensi: Study Buddy" in summary.text
    assert "Filter Pencarian" in summary.text
    stored = await harness.services.discovery_service.get_filters(alice.id)
    assert stored.preferences == ("study_buddy",)

    harness.clear()
    await harness.click(alice.telegram_id, "menu:discover")
    assert harness.photos and harness.photos[-1].photo == "photo-carol"
    assert "Carol" in (harness.photos[-1].caption or "")

    await harness.click(alice.telegram_id, "menu:filters")
    await harness.click(alice.telegram_id, "menu:filters:cat:gender")
    await harness.send_message(alice.telegram_id, "Perempuan")
    await harness.send_message(alice.telegram_id, "Selesai")
    assert "Gender: Perempuan" in harness.messages[-1].text

    await harness.click(alice.telegram_id, "menu:filters:cat:gender")
    await harness.send_message(alice.telegram_id, "Semua Gender")
    await harness.send_message(alice.telegram_id, "Selesai")
    assert "Gender: Semua Gender" in harness.messages[-1].text

    harness.clear()
    await harness.click(alice.telegram_id, "filters:reset")
    assert any("direset" in m.text for m in harness.messages)
    assert "Preferensi: Dating" in harness.messages[-1].text
    reset = await harness.services.discovery_service.get_filters(alice.id)
    assert reset.preferences == ("dating",)
    assert reset.genders == ()

    harness.clear()
    await harness.send_message(alice.telegram_id, "Mulai Cari")
    assert harness.photos and harness.photos[-1].photo == "photo-bob"
    assert not any(
        "Memuat" in (message.text or "")
        for message in harness.messages
    )

    harness.clear()
    await harness.click(alice.telegram_id, "menu:discover")
    assert harness.photos and harness.photos[-1].photo == "photo-bob"
    _assert_no_internal_error(harness)


async def test_discovery_love_match_reveal_and_unmatch(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(
        601, name="Alice", photo_file_id="photo-alice", username="alice_user"
    )
    bob = await make_user(
        602, name="Bob", photo_file_id="photo-bob", username="bob_user"
    )
    harness.usernames[alice.telegram_id] = "alice_user"
    harness.usernames[bob.telegram_id] = "bob_user"
    harness.clear()

    await harness.click(alice.telegram_id, "menu:discover")
    assert harness.photos
    candidate_photo = harness.photos[-1]
    assert candidate_photo.photo == "photo-bob"
    assert "Bob" in (candidate_photo.caption or "")
    assert _inline_buttons(candidate_photo) == []
    assert _reply_labels(candidate_photo) == ["💗", "👎", "💌", "⋯", "🏠"]
    assert not any(
        "Gunakan tombol navigasi di bawah" in (m.text or "")
        for m in harness.messages
    )
    _assert_no_internal_error(harness)

    harness.clear()
    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")
    assert await harness.services.matching_service.list_matches(alice.id) == []

    harness.clear()
    await harness.click(bob.telegram_id, f"disc:like:{alice.id}")
    _assert_no_internal_error(harness)
    matches = await harness.services.matching_service.list_matches(alice.id)
    assert len(matches) == 1
    match_id = matches[0].match_id
    notification_photos = [
        p for p in harness.photos if "It's a Match!" in (p.caption or "")
    ]
    assert {int(p.chat_id) for p in notification_photos} == {
        alice.telegram_id,
        bob.telegram_id,
    }
    by_chat = {int(p.chat_id): p for p in notification_photos}
    assert "Username Telegram: @bob_user" in (by_chat[alice.telegram_id].caption or "")
    assert "Username Telegram: @alice_user" in (by_chat[bob.telegram_id].caption or "")
    assert [
        button.url
        for button in _inline_buttons(by_chat[alice.telegram_id])
        if button.url
    ] == ["https://t.me/bob_user"]
    assert [
        button.url for button in _inline_buttons(by_chat[bob.telegram_id]) if button.url
    ] == ["https://t.me/alice_user"]
    for telegram_id in (alice.telegram_id, bob.telegram_id):
        followups = [
            message
            for message in harness.messages
            if int(message.chat_id) == telegram_id
            and "Lihat Match" in (message.text or "")
        ]
        assert len(followups) == 1
        assert "Pilih Lihat Match" in (followups[0].text or "")
        assert _reply_labels(followups[0]) == [
            "Lihat Match",
            "Cari Profil",
            "Menu Utama",
        ]

    harness.clear()
    await harness.click(bob.telegram_id, f"disc:like:{alice.id}")
    assert not harness.photos
    assert len(await harness.services.matching_service.list_matches(alice.id)) == 1

    harness.clear()
    await harness.click(alice.telegram_id, "menu:matches")
    matches_message = harness.messages[-1]
    assert "Bob" in matches_message.text
    assert _reply_labels(matches_message) == ["1", "Cari Profil", "Menu Utama"]

    harness.clear()
    await harness.send_message(alice.telegram_id, "1")
    assert _reply_labels(matches_message) == ["1", "Cari Profil", "Menu Utama"]
    detail_photo = harness.photos[-1]
    assert not any(
        button.text in {"Kembali ke Daftar", "Menu Utama"}
        for button in _inline_buttons(detail_photo)
    )
    nav_message = harness.messages[-1]
    assert _reply_labels(nav_message) == [
        "💬 Buka Chat",
        "💔 Unmatch",
        "🚫 Blokir",
        "Kembali ke Daftar",
        "Menu Utama",
    ]

    harness.clear()
    await harness.send_message(alice.telegram_id, "💬 Buka Chat")
    _assert_no_internal_error(harness)
    chat_prompt = next(
        message
        for message in harness.messages
        if "Buka chat dengan pasanganmu?" in (message.text or "")
    )
    assert [
        button.url for button in _inline_buttons(chat_prompt) if button.url
    ] == ["https://t.me/bob_user"]
    decline = next(
        button
        for button in _inline_buttons(chat_prompt)
        if button.callback_data == f"match:chat_decline:{match_id}"
    )
    assert decline.text == "Bukan chat dengan @bob_user"
    assert len(await harness.services.matching_service.list_matches(alice.id)) == 1

    harness.clear()
    await harness.click(alice.telegram_id, decline.callback_data or "")
    _assert_no_internal_error(harness)
    assert len(await harness.services.matching_service.list_matches(alice.id)) == 1
    assert any(
        "Profil Match" in (photo.caption or "") for photo in harness.photos
    )

    harness.clear()
    await harness.send_message(alice.telegram_id, "💔 Unmatch")
    confirmation = harness.messages[-1]
    assert _reply_labels(confirmation) == ["Ya, Unmatch", "Batal"]
    assert _inline_buttons(confirmation) == []
    await harness.send_message(alice.telegram_id, "Batal")
    assert any("Profil Match" in (p.caption or "") for p in harness.photos)
    assert len(await harness.services.matching_service.list_matches(alice.id)) == 1

    harness.clear()
    await harness.send_message(alice.telegram_id, "💔 Unmatch")
    await harness.send_message(alice.telegram_id, "Ya, Unmatch")
    _assert_no_internal_error(harness)
    assert await harness.services.matching_service.list_matches(alice.id) == []
    unmatched = await harness.services.matching_service.get_match_detail(
        alice.id, match_id
    )
    assert unmatched.status == "unmatched"
    assert unmatched.chat_url is None
    assert unmatched.contact_available is False


async def test_love_note_preview_confirm_edit_cancel_and_delivery(
    harness: BotHarness, make_user, database
) -> None:
    from sqlalchemy import select

    from app.database.models import Like

    alice = await make_user(601, name="Alice", photo_file_id="photo-alice")
    bob = await make_user(602, name="Bob", photo_file_id="photo-bob")
    carol = await make_user(603, name="Carol", photo_file_id="photo-carol")
    harness.clear()

    await harness.click(alice.telegram_id, f"disc:lovenote:{carol.id}")
    assert any("Love + Note" in (m.text or "") for m in harness.messages)
    await harness.send_message(alice.telegram_id, "Pesan yang akan dibatalkan")
    assert any("Pratinjau Love + Note" in (m.text or "") for m in harness.messages)
    await harness.click(alice.telegram_id, f"ln:edit:{carol.id}")
    await harness.send_message(alice.telegram_id, "Pesan pengganti")
    assert any("Pesan pengganti" in (m.text or "") for m in harness.messages)
    await harness.click(alice.telegram_id, f"ln:cancel:{carol.id}")
    async with database.session_factory() as session:
        likes = (await session.execute(select(Like))).scalars().all()
    assert likes == []
    _assert_no_internal_error(harness)

    harness.clear()
    await harness.click(alice.telegram_id, f"disc:lovenote:{bob.id}")
    await harness.send_message(alice.telegram_id, "Halo Bob, salam kenal!")
    preview = next(
        m for m in harness.messages if "Pratinjau Love + Note" in (m.text or "")
    )
    assert "Bob" in (preview.text or "")
    assert "Halo Bob, salam kenal!" in (preview.text or "")
    await harness.click(alice.telegram_id, f"ln:send:{bob.id}")
    async with database.session_factory() as session:
        like = (
            await session.execute(
                select(Like).where(
                    Like.sender_id == alice.id,
                    Like.receiver_id == bob.id,
                )
            )
        ).scalar_one()
    assert like.note == "Halo Bob, salam kenal!"

    harness.clear()
    await harness.click(bob.telegram_id, f"disc:like:{alice.id}")
    notifications = [
        photo for photo in harness.photos if "It's a Match!" in (photo.caption or "")
    ]
    by_chat = {int(photo.chat_id): photo for photo in notifications}
    assert "💌 Pesan untukmu: Halo Bob, salam kenal!" in (
        by_chat[bob.telegram_id].caption or ""
    )
    assert "Halo Bob, salam kenal!" not in (
        by_chat[alice.telegram_id].caption or ""
    )
    matches = await harness.services.matching_service.list_matches(bob.id)
    assert len(matches) == 1
    assert matches[0].incoming_note == "Halo Bob, salam kenal!"
    _assert_no_internal_error(harness)


async def test_discovery_pass_and_block_flow(harness: BotHarness, make_user) -> None:
    alice = await make_user(611, name="Alice")
    bob = await make_user(612, name="Bob")
    harness.clear()

    await harness.click(alice.telegram_id, f"disc:pass:{bob.id}")
    _assert_no_internal_error(harness)
    harness.clear()
    await harness.click(alice.telegram_id, "menu:discover")
    assert not harness.photos
    assert any("Belum ada profil" in m.text for m in harness.messages)

    carol = await make_user(613, name="Carol")
    harness.clear()
    await harness.click(alice.telegram_id, f"disc:block:{carol.id}")
    _assert_no_internal_error(harness)
    assert await harness.services.moderation_service.block_user(alice.id, carol.id) is False


async def test_discovery_reply_keyboard_actions_and_love_note_input(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(9911, name="Alice", username="disc_alice")
    bob = await make_user(9912, name="Bob", username="disc_bob")
    harness.clear()

    await harness.click(alice.telegram_id, "menu:discover")
    candidate_photo = harness.photos[-1]
    assert _reply_labels(candidate_photo) == ["💗", "👎", "💌", "⋯", "🏠"]

    harness.clear()
    await harness.send_message(alice.telegram_id, "⋯")
    assert _reply_labels(harness.messages[-1]) == [
        "🚫 Blokir",
        "⚠️ Laporkan",
        "🔍 Filter",
        "Kembali",
    ]
    await harness.send_message(alice.telegram_id, "Kembali")
    assert harness.photos and harness.photos[-1].photo == "photo-file-id"
    assert _reply_labels(harness.photos[-1]) == ["💗", "👎", "💌", "⋯", "🏠"]

    harness.clear()
    await harness.send_message(alice.telegram_id, "💌")
    prompt = harness.messages[-1]
    assert "Love + Note" in (prompt.text or "")
    assert _reply_labels(prompt) == ["Batal"]
    await harness.send_message(alice.telegram_id, "Batal")
    assert harness.photos and _reply_labels(harness.photos[-1]) == [
        "💗",
        "👎",
        "💌",
        "⋯",
        "🏠",
    ]

    harness.clear()
    await harness.send_message(alice.telegram_id, "💌")
    await harness.send_message(alice.telegram_id, "Halo Bob")
    preview = harness.messages[-1]
    assert "Pratinjau Love + Note" in (preview.text or "")
    assert _reply_labels(preview) == ["Kirim", "Ubah", "Batal"]
    await harness.send_message(alice.telegram_id, "Ubah")
    assert _reply_labels(harness.messages[-1]) == ["Batal"]
    await harness.send_message(alice.telegram_id, "Halo Bob lagi")
    await harness.send_message(alice.telegram_id, "Kirim")
    _assert_no_internal_error(harness)
    views, total = await harness.services.likes_service.list_incoming_likes(
        bob.id, limit=10, offset=0
    )
    assert total == 1 and len(views) == 1
    assert views[0].note == "Halo Bob lagi"

    harness.clear()
    await harness.send_message(alice.telegram_id, "👎")
    assert _reply_labels(harness.messages[-1]) == ["Filter", "Menu Utama"]
    assert any("Belum ada profil" in (m.text or "") for m in harness.messages)


async def test_report_flow_with_description(harness: BotHarness, make_user, database) -> None:
    from sqlalchemy import select

    from app.database.models import Report

    alice = await make_user(621, name="Alice")
    bob = await make_user(622, name="Bob")
    harness.clear()

    await harness.click(alice.telegram_id, f"disc:report:{bob.id}")
    prompt = harness.messages[-1]
    assert "alasan laporan" in (prompt.text or "").lower()
    assert _reply_labels(prompt) == [
        "1",
        "2",
        "3",
        "4",
        "5",
        "Batal",
        "Menu Utama",
    ]
    await harness.send_message(alice.telegram_id, "1")
    assert "penjelasan singkat" in harness.messages[-1].text.lower()
    await harness.send_message(alice.telegram_id, "Mengirim spam terus menerus")
    _assert_no_internal_error(harness)
    assert any("Laporan kamu telah dikirim" in m.text for m in harness.messages)

    async with database.session_factory() as session:
        report = (await session.execute(select(Report))).scalar_one()
    assert report.category == "spam"
    assert report.description == "Mengirim spam terus menerus"
    assert report.status == "open"


async def test_public_bot_has_no_admin_commands_or_callbacks(
    harness: BotHarness, make_user, moderation_service, database
) -> None:
    from sqlalchemy import select

    from app.database.models import Report

    admin_id = ADMIN_TELEGRAM_ID
    alice = await make_user(631, name="Admin Sized")
    bob = await make_user(632, name="Bob")
    alice = await harness.services.auth_service.get_user_by_id(alice.id)
    assert alice is not None
    await harness.services.auth_service.get_or_create_user(admin_id)
    report_id = await moderation_service.report_user(
        alice.id, bob.id, "spam", "spam"
    )
    harness.clear()

    for command in ("/admin", "/reports", f"/restore {bob.telegram_id}"):
        harness.clear()
        await harness.send_message(admin_id, command)
        text = _all_sent_text(harness)
        assert "Total pengguna" not in text
        assert "Laporan #" not in text
        assert "berhasil dipulihkan" not in text
        assert _has_admin_report_buttons(harness) is False

    harness.clear()
    await harness.click(admin_id, "admin:reports")
    assert "Laporan #" not in _all_sent_text(harness)
    assert _has_admin_report_buttons(harness) is False
    assert "tidak berlaku" in (harness.callback_answers[-1].text or "")

    harness.clear()
    await harness.click(admin_id, f"adm:rv:{report_id}:ban")
    assert _has_admin_report_buttons(harness) is False
    bob_after = await harness.services.auth_service.get_user_by_id(bob.id)
    assert bob_after is not None and bob_after.account_status == "active"
    async with database.session_factory() as session:
        report = (
            await session.execute(select(Report).where(Report.id == report_id))
        ).scalar_one()
        assert report.status == "open"
    _assert_no_internal_error(harness)


async def test_public_bot_menu_numeric_navigation_and_invalid_input(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(641, name="Alice", photo_file_id="photo-alice")
    bob = await make_user(642, name="Bob", photo_file_id="photo-bob")
    assert alice.id and bob.id
    harness.clear()
    await harness.click(alice.telegram_id, "menu:home")
    assert "Menu Utama" in harness.messages[-1].text
    await harness.send_message(alice.telegram_id, "9")
    assert any("Pilihan tidak dikenal" in m.text for m in harness.messages)
    await harness.send_message(alice.telegram_id, "1")
    assert harness.photos
    assert "Bob" in (harness.photos[-1].caption or "")
    harness.clear()
    await harness.click(alice.telegram_id, "menu:home")
    harness.clear()
    await harness.send_message(alice.telegram_id, "bukan angka")
    assert any("Pilihan tidak dikenal" in m.text for m in harness.messages)
    _assert_no_internal_error(harness)


async def test_numeric_menus_only_route_in_their_active_state(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(711, name="Alice", username="num_alice")
    bob = await make_user(712, name="Bob", username="num_bob")
    await harness.services.likes_service.like_user(alice.id, bob.id)
    await harness.services.likes_service.like_user(bob.id, alice.id)
    harness.clear()
    await harness.click(alice.telegram_id, "menu:home")

    await harness.send_message(alice.telegram_id, "4")
    assert _reply_labels(harness.messages[-1]) == ["1", "Cari Profil", "Menu Utama"]
    harness.clear()
    await harness.send_message(alice.telegram_id, "Menu Utama")
    assert _reply_labels(harness.messages[-1]) == [
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
    ]

    wizard = await make_user(
        713, name="Wizard", verify=True, create_profile=False, username="num_wizard"
    )
    harness.clear()
    await harness.click(wizard.telegram_id, "menu:profile")
    assert "Kirim foto profil" in (harness.messages[-1].text or "")
    harness.clear()
    await harness.send_message(wizard.telegram_id, "1")
    assert harness.photos == []
    assert "Kirim foto profil berupa gambar." == harness.messages[-1].text
    user = await harness.services.auth_service.get_user_by_id(wizard.id)
    assert user is not None and user.telegram_username == "num_wizard"


async def test_account_deletion_removes_evidence_and_restarts_without_email(
    harness: BotHarness,
) -> None:
    chat_id = 509
    user, verification = await _submit_pending_campus_outfit(harness, chat_id)
    old_id = user.id
    assert len(list(harness.services.storage._root.iterdir())) == 1
    assert verification.storage_key is not None

    harness.clear()
    await harness.click(chat_id, "settings:delete_confirm")
    _assert_no_internal_error(harness)
    assert await harness.services.auth_service.get_user_by_telegram_id(chat_id) is None
    assert list(harness.services.storage._root.iterdir()) == []
    deleted_message = harness.messages[-1]
    assert "Buat Akun Baru" in deleted_message.text
    assert "Nanti Saja" in deleted_message.text
    assert _reply_labels(deleted_message) == ["Buat Akun Baru", "Nanti Saja"]
    async with harness.services.database.session_factory() as session:
        assert await VerificationRepository(session).get_latest(old_id) is None

    memory = getattr(harness.dispatcher.storage, "storage", None)
    if isinstance(memory, dict):
        memory.clear()
    harness.clear()
    await harness.send_message(chat_id, "/start", username="Fresh_Again")
    new_user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert new_user is not None
    assert new_user.id != old_id
    assert new_user.email is None
    assert new_user.email_verified is False
    assert "Campus Outfit" in harness.messages[-1].text
    assert "OTP" not in harness.messages[-1].text


async def test_account_deletion_choices_create_fresh_or_postpone(
    harness: BotHarness,
) -> None:
    chat_later = 541
    old_user, _ = await _submit_pending_campus_outfit(harness, chat_later)
    old_id = old_user.id

    harness.clear()
    await harness.click(chat_later, "settings:delete_confirm")
    deletion = harness.messages[-1]
    assert _reply_labels(deletion) == ["Buat Akun Baru", "Nanti Saja"]
    assert await harness.services.auth_service.get_user_by_telegram_id(chat_later) is None

    harness.clear()
    await harness.send_message(chat_later, "Nanti Saja", username="Later_User")
    _assert_no_internal_error(harness)
    assert "/start" in harness.messages[-1].text
    assert "Campus Outfit" not in harness.messages[-1].text
    assert not any("Kirim foto" in (m.text or "") for m in harness.messages)

    harness.clear()
    await harness.send_message(chat_later, "/start", username="Later_Fresh")
    later_user = await harness.services.auth_service.get_user_by_telegram_id(chat_later)
    assert later_user is not None and later_user.id != old_id
    assert await harness.services.profile_service.get_profile(later_user.id) is None
    assert "Campus Outfit" in harness.messages[-1].text

    chat_create = 542
    old_create, _ = await _submit_pending_campus_outfit(harness, chat_create)
    harness.clear()
    await harness.click(chat_create, "settings:delete_confirm")
    harness.clear()
    await harness.send_message(
        chat_create, "Buat Akun Baru", username="Create_Fresh"
    )
    _assert_no_internal_error(harness)
    created = await harness.services.auth_service.get_user_by_telegram_id(chat_create)
    assert created is not None and created.id != old_create.id
    assert created.email is None and created.email_verified is False
    assert created.telegram_username == "create_fresh"
    assert await harness.services.profile_service.get_profile(created.id) is None
    assert "Campus Outfit" in harness.messages[-1].text
    assert "OTP" not in _all_sent_text(harness)



async def test_post_delete_later_tolerates_surrounding_whitespace(
    harness: BotHarness,
) -> None:
    chat_id = 543
    old_user, _ = await _submit_pending_campus_outfit(harness, chat_id)

    harness.clear()
    await harness.click(chat_id, "settings:delete_confirm")
    assert await harness.services.auth_service.get_user_by_telegram_id(chat_id) is None

    harness.clear()
    await harness.send_message(chat_id, "  Nanti Saja  ", username="Padded_Later")
    _assert_no_internal_error(harness)
    assert "/start" in harness.messages[-1].text
    assert not any("Campus Outfit" in (m.text or "") for m in harness.messages)

    await harness.send_message(chat_id, "/start", username="Padded_Later")
    created = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert created is not None and created.id != old_user.id


async def test_campus_outfit_submission_notifies_admin_via_admin_bot(
    harness: BotHarness, monkeypatch
) -> None:
    from sqlalchemy import select

    from app.database.models import CampusOutfitVerification

    admin_session = FakeSession()
    notifier_bot = Bot(
        token="123456:ADMIN-NOTIFY",
        session=admin_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    observed_notifier_statuses: list[list[tuple[int, str]]] = []
    observed_user_id: int | None = None
    original_send = notifier_bot.send_message

    async def observed_send(*args, **kwargs):
        assert observed_user_id is not None
        async with harness.services.database.session_factory() as session:
            rows = (
                await session.execute(
                    select(CampusOutfitVerification).where(
                        CampusOutfitVerification.user_id == observed_user_id
                    )
                )
            ).scalars().all()
            observed_notifier_statuses.append([(row.id, row.status) for row in rows])
        return await original_send(*args, **kwargs)

    monkeypatch.setattr(notifier_bot, "send_message", observed_send)
    monkeypatch.setitem(harness.dispatcher, "admin_notifier_bot", notifier_bot)
    chat_id = 901
    await harness.send_message(chat_id, "/start", username="notify_user")
    await harness.send_message(chat_id, "Saya Setuju", username="notify_user")
    await harness.send_message(chat_id, "bukan foto", username="notify_user")
    assert not admin_session.requests
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None
    observed_user_id = user.id

    await harness.send_photo(chat_id, "private-photo-file-id", username="notify_user")
    verification = await _latest_verification(harness, user.id)
    assert verification is not None
    admin_messages = [
        request for request in admin_session.requests if isinstance(request, SendMessage)
    ]
    assert len(admin_messages) == 1
    notification = admin_messages[0]
    assert int(notification.chat_id) == ADMIN_TELEGRAM_ID
    assert observed_notifier_statuses == [[(verification.id, "PENDING_REVIEW")]]
    assert verification.storage_key is not None
    assert f"#{verification.id}" in (notification.text or "")
    assert str(user.telegram_id) in (notification.text or "")
    assert "private-photo-file-id" not in (notification.text or "")
    assert verification.storage_key not in (notification.text or "")
    assert _inline_buttons(notification) == []
    assert _reply_labels(notification) == [
        f"Tinjau Pengajuan #{verification.id}",
        "Verifikasi",
    ]
    assert "diperiksa" in _all_sent_text(harness)

    harness.clear()
    admin_session.requests.clear()
    await harness.send_photo(chat_id, "second-photo", username="notify_user")
    repeated_admin_messages = [
        request for request in admin_session.requests if isinstance(request, SendMessage)
    ]
    assert repeated_admin_messages == []
    assert "belum terverifikasi" in _all_sent_text(harness)


async def test_invalid_campus_outfit_file_does_not_notify_admin(
    harness: BotHarness, monkeypatch
) -> None:
    admin_session = FakeSession()
    notifier_bot = Bot(
        token="123456:ADMIN-NOTIFY",
        session=admin_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    async def invalid_content(*args, **kwargs):
        yield b"not-an-image"

    monkeypatch.setattr(harness.session, "stream_content", invalid_content)
    monkeypatch.setitem(harness.dispatcher, "admin_notifier_bot", notifier_bot)
    chat_id = 903
    await harness.send_message(chat_id, "/start", username="invalid_image")
    await harness.send_message(chat_id, "Saya Setuju", username="invalid_image")
    await harness.send_photo(chat_id, "invalid-file-id", username="invalid_image")

    assert admin_session.requests == []
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None
    assert await _latest_verification(harness, user.id) is None
    assert list(harness.services.storage._root.iterdir()) == []
    assert "JPG, PNG, atau WEBP" in _all_sent_text(harness)
    _assert_no_internal_error(harness)


async def test_admin_notification_failure_does_not_affect_submission(
    harness: BotHarness, monkeypatch
) -> None:
    admin_session = FakeSession()
    notifier_bot = Bot(
        token="123456:ADMIN-NOTIFY",
        session=admin_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    async def fail_send(*args, **kwargs):
        raise RuntimeError("admin bot unavailable")

    monkeypatch.setattr(notifier_bot, "send_message", fail_send)
    monkeypatch.setitem(harness.dispatcher, "admin_notifier_bot", notifier_bot)
    chat_id = 902
    await harness.send_message(chat_id, "/start", username="notify_fail")
    await harness.send_message(chat_id, "Saya Setuju", username="notify_fail")
    await harness.send_photo(chat_id, "private-photo-fail", username="notify_fail")
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None
    verification = await _latest_verification(harness, user.id)
    assert verification is not None and verification.status == "PENDING_REVIEW"
    assert "diperiksa" in _all_sent_text(harness)
    _assert_no_internal_error(harness)


async def test_username_is_synced_from_telegram_profile(harness: BotHarness) -> None:
    chat_id = 510
    await harness.send_message(chat_id, "/start", username="User_One")
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None and user.telegram_username == "user_one"

    await harness.send_message(chat_id, "Saya Setuju", username="Changed_Two")
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None and user.telegram_username == "changed_two"


async def test_active_match_detail_uses_latest_username(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(
        511, name="Alice", photo_file_id="photo-alice", username="alice_user"
    )
    bob = await make_user(
        512, name="Bob", photo_file_id="photo-bob", username="bob_old"
    )
    harness.usernames[alice.telegram_id] = "alice_user"
    harness.usernames[bob.telegram_id] = "bob_old"

    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")
    harness.clear()
    await harness.click(bob.telegram_id, f"disc:like:{alice.id}")
    _assert_no_internal_error(harness)
    matches = await harness.services.matching_service.list_matches(alice.id)
    assert len(matches) == 1
    match_id = matches[0].match_id

    harness.clear()
    await harness.click(alice.telegram_id, f"match:view:{match_id}")
    initial = harness.photos[-1]
    assert "Username Telegram: @bob_old" in (initial.caption or "")
    assert _inline_buttons(initial) == []

    await harness.send_message(alice.telegram_id, "💬 Buka Chat")
    first_prompt = next(
        message
        for message in harness.messages
        if "Buka chat dengan pasanganmu?" in (message.text or "")
    )
    assert [
        button.url for button in _inline_buttons(first_prompt) if button.url
    ] == ["https://t.me/bob_old"]

    await harness.send_message(bob.telegram_id, "/start", username="Bob_Renamed")
    user = await harness.services.auth_service.get_user_by_telegram_id(bob.telegram_id)
    assert user is not None and user.telegram_username == "bob_renamed"

    harness.clear()
    await harness.click(alice.telegram_id, f"match:view:{match_id}")
    _assert_no_internal_error(harness)
    updated = harness.photos[-1]
    assert "Username Telegram: @bob_renamed" in (updated.caption or "")
    assert "bob_old" not in (updated.caption or "")
    assert _inline_buttons(updated) == []

    harness.clear()
    await harness.send_message(alice.telegram_id, "💬 Buka Chat")
    latest_prompt = next(
        message
        for message in harness.messages
        if "Buka chat dengan pasanganmu?" in (message.text or "")
    )
    assert [
        button.url for button in _inline_buttons(latest_prompt) if button.url
    ] == ["https://t.me/bob_renamed"]
    assert "bob_old" not in (latest_prompt.text or "")


async def test_menu_home_returns_to_main_menu(harness: BotHarness, make_user) -> None:
    chat_id = 506
    await make_user(chat_id)
    harness.clear()
    await harness.click(chat_id, "menu:home")
    _assert_no_internal_error(harness)
    assert any("Menu Utama" in m.text for m in harness.messages)
    assert harness.callback_answers


async def test_menu_home_after_match_shows_main_menu_not_photo_onboarding(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(
        671, name="Alice", photo_file_id="photo-alice", username="alice_user"
    )
    bob = await make_user(
        672, name="Bob", photo_file_id="photo-bob", username="bob_user"
    )
    harness.usernames[alice.telegram_id] = "alice_user"
    harness.usernames[bob.telegram_id] = "bob_user"

    await harness.click(alice.telegram_id, "menu:home")
    await harness.click(bob.telegram_id, "menu:home")
    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")
    harness.clear()
    await harness.click(bob.telegram_id, f"disc:like:{alice.id}")
    _assert_no_internal_error(harness)
    assert any("It's a Match!" in (photo.caption or "") for photo in harness.photos)

    for user in (alice, bob):
        harness.clear()
        await harness.click(user.telegram_id, "menu:home")
        _assert_no_internal_error(harness)
        assert any("Menu Utama" in message.text for message in harness.messages)
        assert not any(
            "Kirim foto profil" in message.text for message in harness.messages
        )


async def test_incomplete_profile_menu_home_still_starts_photo_onboarding(
    harness: BotHarness, make_user
) -> None:
    user = await make_user(673, verify=True, create_profile=False)
    harness.clear()
    await harness.click(user.telegram_id, "menu:home")
    _assert_no_internal_error(harness)
    assert any("Lengkapi Profil" in message.text for message in harness.messages)
    assert any("Kirim foto profil" in message.text for message in harness.messages)


async def test_stale_callback_is_safely_answered(harness: BotHarness) -> None:
    await harness.click(700, "unknown:callback")
    assert harness.callback_answers
    assert "tidak berlaku" in (harness.callback_answers[-1].text or "")


def _has_admin_report_buttons(harness: BotHarness) -> bool:
    for message in harness.messages:
        for button in _inline_buttons(message):
            if button.callback_data and button.callback_data.startswith("adm:rv:"):
                return True
    return False


async def test_block_list_pagination_detail_unblock_and_refresh(
    harness: BotHarness, make_user, moderation_service
) -> None:
    alice = await make_user(651, name="Alice", photo_file_id="photo-alice")
    blocked = [
        await make_user(652 + index, name=f"Blokir {index}", photo_file_id=f"photo-{index}")
        for index in range(6)
    ]
    for target in blocked:
        await moderation_service.block_user(alice.id, target.id)
    harness.clear()

    harness.clear()
    await harness.click(alice.telegram_id, "menu:home")
    menu = harness.messages[-1]
    assert "Daftar Blokir" in menu.text
    assert _reply_labels(menu) == ["1", "2", "3", "4", "5", "6", "7"]

    harness.clear()
    await harness.send_message(alice.telegram_id, "6")
    first_page = harness.messages[-1]
    assert "Halaman 1/2" in first_page.text
    assert "Total: 6" in first_page.text
    assert _reply_labels(first_page) == [
        "1",
        "2",
        "3",
        "4",
        "5",
        "Berikutnya",
        "Kembali",
        "Menu Utama",
    ]
    assert _inline_buttons(first_page) == []

    harness.clear()
    await harness.send_message(alice.telegram_id, "Berikutnya")
    second_page = harness.messages[-1]
    assert "Halaman 2/2" in second_page.text
    assert _reply_labels(second_page) == [
        "1",
        "Sebelumnya",
        "Kembali",
        "Menu Utama",
    ]
    page_two, _ = await moderation_service.list_blocked_users(
        alice.id, limit=1, offset=5
    )
    target_id = page_two[0].user_id

    harness.clear()
    await harness.send_message(alice.telegram_id, "1")
    assert harness.photos
    detail = harness.photos[-1]
    assert "Detail Pengguna Diblokir" in (detail.caption or "")
    assert "Daftar Blokir" not in (detail.caption or "")
    assert _inline_buttons(detail) == []
    assert _reply_labels(detail) == [
        "Buka Blokir",
        "Kembali ke Daftar",
        "Menu Utama",
    ]

    harness.clear()
    await harness.send_message(alice.telegram_id, "Buka Blokir")
    confirmation = harness.photos[-1]
    assert "Konfirmasi Buka Blokir" in (confirmation.caption or "")
    assert _inline_buttons(confirmation) == []
    assert _reply_labels(confirmation) == [
        "Konfirmasi Unblock",
        "Batal",
    ]

    harness.clear()
    await harness.send_message(alice.telegram_id, "Batal")
    assert "Detail Pengguna Diblokir" in (harness.photos[-1].caption or "")
    assert await moderation_service.get_blocked_user(alice.id, target_id) is not None

    harness.clear()
    await harness.send_message(alice.telegram_id, "Buka Blokir")
    await harness.send_message(alice.telegram_id, "Konfirmasi Unblock")
    assert any("Blokir terhadap" in (m.text or "") for m in harness.messages)
    assert "Halaman 1/1" in harness.messages[-1].text
    assert "Total: 5" in harness.messages[-1].text
    assert _inline_buttons(harness.messages[-1]) == []
    assert await moderation_service.get_blocked_user(alice.id, target_id) is None
    remaining, total = await moderation_service.list_blocked_users(
        alice.id, limit=10, offset=0
    )
    assert total == 5
    assert target_id not in {item.user_id for item in remaining}
    _assert_no_internal_error(harness)


async def test_block_list_callback_manipulation_is_rejected(
    harness: BotHarness, make_user, moderation_service
) -> None:
    alice = await make_user(661, name="Alice")
    bob = await make_user(662, name="Bob")
    carol = await make_user(663, name="Carol")
    await moderation_service.block_user(alice.id, bob.id)
    await moderation_service.block_user(carol.id, alice.id)
    harness.clear()

    await harness.click(bob.telegram_id, f"blocks:view:{alice.id}:0")
    assert any(
        "tidak ada dalam daftar blokir" in (answer.text or "")
        for answer in harness.callback_answers
    )
    assert not harness.photos

    harness.clear()
    await harness.click(bob.telegram_id, f"blocks:unblock:{alice.id}:0")
    assert not harness.photos
    assert await moderation_service.get_blocked_user(alice.id, bob.id) is not None

    harness.clear()
    await harness.click(alice.telegram_id, f"blocks:unblock:{carol.id}:0")
    carol_list, _ = await moderation_service.list_blocked_users(
        carol.id, limit=10, offset=0
    )
    assert {item.user_id for item in carol_list} == {alice.id}

    harness.clear()
    await harness.click(alice.telegram_id, "blocks:unblock:abc:0")
    assert "Tombol tidak valid." in (harness.callback_answers[-1].text or "")

    harness.clear()
    await harness.click(alice.telegram_id, "blocks:page:x")
    assert "Tombol tidak valid." in (harness.callback_answers[-1].text or "")
    _assert_no_internal_error(harness)


async def test_love_note_validation_duplicate_callback_and_incoming_note(
    harness: BotHarness, make_user, database
) -> None:
    from sqlalchemy import func, select

    from app.database.models import Like, Match

    alice = await make_user(671, name="Alice", photo_file_id="photo-alice")
    bob = await make_user(672, name="Bob", photo_file_id="photo-bob")
    harness.clear()

    await harness.click(alice.telegram_id, f"disc:lovenote:{bob.id}")
    await harness.send_message(alice.telegram_id, "x" * 201)
    assert any("maksimal 200 karakter" in m.text for m in harness.messages)
    async with database.session_factory() as session:
        assert (
            await session.execute(select(func.count(Like.id)))
        ).scalar_one() == 0

    await harness.send_message(alice.telegram_id, "x" * 200)
    assert any("Pratinjau Love + Note" in m.text for m in harness.messages)
    await harness.click(alice.telegram_id, f"ln:send:{bob.id}")
    async with database.session_factory() as session:
        stored = (
            await session.execute(
                select(Like).where(
                    Like.sender_id == alice.id, Like.receiver_id == bob.id
                )
            )
        ).scalar_one()
    assert stored.note == "x" * 200

    await harness.click(bob.telegram_id, f"disc:like:{alice.id}")
    assert len(await harness.services.matching_service.list_matches(alice.id)) == 1
    harness.clear()
    await harness.click(alice.telegram_id, f"ln:send:{bob.id}")
    assert any(
        "Sesi Love + Note tidak valid" in (answer.text or "")
        for answer in harness.callback_answers
    )
    async with database.session_factory() as session:
        like_count = (
            await session.execute(
                select(func.count(Like.id)).where(
                    Like.sender_id == alice.id, Like.receiver_id == bob.id
                )
            )
        ).scalar_one()
        match_count = (await session.execute(select(func.count(Match.id)))).scalar_one()
    assert like_count == 1
    assert match_count == 1
    matches = await harness.services.matching_service.list_matches(bob.id)
    assert matches[0].incoming_note == "x" * 200
    _assert_no_internal_error(harness)


async def test_database_error_is_reported_without_internal_details(
    harness: BotHarness, make_user, monkeypatch
) -> None:
    from sqlalchemy.exc import OperationalError

    alice = await make_user(681, name="Alice")
    bob = await make_user(682, name="Bob")

    async def boom(*args, **kwargs):
        raise OperationalError(
            "SELECT likes.note FROM likes",
            {},
            Exception("column likes.note does not exist"),
        )

    monkeypatch.setattr(harness.services.likes_service, "like_user", boom)
    harness.clear()
    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")
    text = _all_sent_text(harness)
    assert "Terjadi kesalahan" in text
    assert "likes.note" not in text
    assert "does not exist" not in text
    assert any(
        answer.text == "Terjadi kesalahan. Silakan coba lagi."
        for answer in harness.callback_answers
    )


async def test_match_notification_failure_does_not_rollback_match(
    harness: BotHarness, make_user, monkeypatch
) -> None:
    alice = await make_user(691, name="Alice")
    bob = await make_user(692, name="Bob")
    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")

    async def boom(*args, **kwargs):
        raise RuntimeError("telegram delivery failed")

    monkeypatch.setattr(harness.bot, "send_photo", boom)
    harness.clear()
    await harness.click(bob.telegram_id, f"disc:like:{alice.id}")

    matches = await harness.services.matching_service.list_matches(alice.id)
    assert len(matches) == 1
    matches_bob = await harness.services.matching_service.list_matches(bob.id)
    assert len(matches_bob) == 1
    _assert_no_internal_error(harness)


async def test_username_gate_blocks_features_and_resumes(harness: BotHarness) -> None:
    chat_id = 801
    await harness.send_message(chat_id, "/start", username="")
    assert "Username Telegram Dibutuhkan" in harness.messages[-1].text
    assert _reply_labels(harness.messages[-1]) == ["Cek Username Lagi"]
    assert _inline_buttons(harness.messages[-1]) == []

    harness.clear()
    await harness.send_message(chat_id, "Saya Setuju", username="")
    _assert_no_internal_error(harness)
    assert "Username Telegram Dibutuhkan" in harness.messages[-1].text

    for data in ("menu:discover", "menu:profile", "menu:likes", "verify:start"):
        harness.clear()
        await harness.click(chat_id, data, username="")
        _assert_no_internal_error(harness)
        assert any(
            "Username Telegram Dibutuhkan" in (m.text or "")
            for m in harness.messages
        ), data

    harness.clear()
    await harness.send_message(chat_id, "Cek Username Lagi", username="")
    assert any(
        "Username Telegram Dibutuhkan" in (m.text or "")
        for m in harness.messages
    )

    harness.clear()
    await harness.send_message(chat_id, "Cek Username Lagi", username="Now_Set")
    _assert_no_internal_error(harness)
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None and user.telegram_username == "now_set"
    assert any("Campus Outfit" in (m.text or "") for m in harness.messages)


async def test_incoming_like_notification_view_nope_and_love(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(
        811, name="Alice", photo_file_id="photo-alice", username="alice_user"
    )
    bob = await make_user(
        812, name="Bob", photo_file_id="photo-bob", username="bob_user"
    )
    harness.usernames[alice.telegram_id] = "alice_user"
    harness.usernames[bob.telegram_id] = "bob_user"

    harness.clear()
    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")
    _assert_no_internal_error(harness)
    bob_prompts = [
        m for m in harness.messages if int(m.chat_id) == bob.telegram_id
    ]
    assert len(bob_prompts) == 1
    prompt = bob_prompts[0]
    assert prompt.text == "Ada yang Like kamu nih! 💗\n\nMau lihat siapa orangnya?"
    assert "Alice" not in (prompt.text or "")
    assert "alice_user" not in (prompt.text or "")
    assert _inline_buttons(prompt) == []
    assert _reply_labels(prompt) == ["💗 Mau lihat", "🙈 Ngga dulu"]
    incoming_views, incoming_total = (
        await harness.services.likes_service.list_incoming_likes(
            bob.id, limit=1, offset=0
        )
    )
    assert incoming_total == 1
    like_id = incoming_views[0].like_id

    harness.clear()
    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")
    assert [m for m in harness.messages if int(m.chat_id) == bob.telegram_id] == []

    harness.clear()
    await harness.send_message(bob.telegram_id, "💗 Mau lihat")
    _assert_no_internal_error(harness)
    assert len(harness.photos) == 1
    caption = harness.photos[0].caption or ""
    assert "Profil Like Masuk" in caption
    assert "Alice" in caption
    assert "alice_user" not in caption
    assert _inline_buttons(harness.photos[0]) == []
    assert harness.photos[0].reply_markup is None
    profile_keyboard = harness.messages[-1].reply_markup
    assert profile_keyboard is not None
    assert [
        [button.text for button in row] for row in profile_keyboard.keyboard
    ] == [
        ["💗 Love", "👎 Pass"],
        ["↩️ Kembali ke Daftar"],
        ["🏠 Menu Utama"],
    ]
    assert await harness.services.likes_service.get_incoming_like(
        bob.id, like_id
    ) is not None

    harness.clear()
    await harness.send_message(bob.telegram_id, "🙈 Ngga dulu")
    _assert_no_internal_error(harness)
    assert any(
        "Kamu bisa melihat Like masuk kapan saja" in (m.text or "")
        for m in harness.messages
    )
    assert await harness.services.likes_service.get_incoming_like(
        bob.id, like_id
    ) is not None
    assert await harness.services.matching_service.list_matches(bob.id) == []
    from sqlalchemy import func, select

    from app.database.models import Pass

    async with harness.services.database.session_factory() as session:
        pass_count = (
            await session.execute(
                select(func.count(Pass.id)).where(
                    Pass.sender_id == bob.id,
                    Pass.receiver_id == alice.id,
                )
            )
        ).scalar_one()
    assert pass_count == 0

    harness.clear()
    await harness.click(bob.telegram_id, "menu:likes")
    _assert_no_internal_error(harness)
    likes_list = harness.messages[-1]
    assert "Likes You" in (likes_list.text or "")
    assert "Pilih nomor Like untuk membuka profil pengirimnya." in (
        likes_list.text or ""
    )
    assert _reply_labels(likes_list) == ["1", "Cari Profil", "Menu Utama"]
    assert _inline_buttons(likes_list) == []
    assert await harness.services.likes_service.get_incoming_like(
        bob.id, like_id
    ) is not None

    harness.clear()
    await harness.send_message(bob.telegram_id, "1")
    _assert_no_internal_error(harness)
    assert len(harness.photos) == 1
    assert "Profil Like Masuk" in (harness.photos[0].caption or "")
    assert await harness.services.likes_service.get_incoming_like(
        bob.id, like_id
    ) is not None

    harness.clear()
    await harness.send_message(bob.telegram_id, "💗 Love")
    _assert_no_internal_error(harness)
    assert any("saling Love" in (m.text or "") for m in harness.messages)
    matches = await harness.services.matching_service.list_matches(bob.id)
    assert len(matches) == 1 and matches[0].status == "active"
    assert await harness.services.likes_service.get_incoming_like(
        bob.id, like_id
    ) is None
    assert await harness.services.likes_service.get_incoming_like(
        bob.id, like_id
    ) is None


async def test_incoming_like_pass_and_stale_callbacks(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(821, name="Alice", username="alice_user")
    bob = await make_user(822, name="Bob", username="bob_user")
    harness.usernames[alice.telegram_id] = "alice_user"
    harness.usernames[bob.telegram_id] = "bob_user"
    created = await harness.services.likes_service.like_user(alice.id, bob.id)
    assert created.like_id is not None
    like_id = created.like_id

    harness.clear()
    await harness.click(bob.telegram_id, f"likes:pass:{like_id}")
    _assert_no_internal_error(harness)
    assert any(
        "di-Pass" in (answer.text or "")
        for answer in harness.callback_answers
    )
    assert await harness.services.likes_service.get_incoming_like(
        bob.id, like_id
    ) is None
    assert await harness.services.matching_service.list_matches(bob.id) == []

    for data in (
        f"likes:view:{like_id}:0",
        f"likes:love:{like_id}",
        f"likes:pass:{like_id}",
        f"likes:nope:{like_id}",
    ):
        harness.clear()
        await harness.click(bob.telegram_id, data)
        _assert_no_internal_error(harness)
        assert any(
            "tidak berlaku" in (answer.text or "")
            for answer in harness.callback_answers
        ), data
        assert harness.photos == []
        assert await harness.services.matching_service.list_matches(bob.id) == []


async def test_incoming_like_profile_contextual_keyboard_lifecycle(
    harness: BotHarness, make_user
) -> None:
    receiver = await make_user(841, name="Receiver", username="receiver_u")
    sender = await make_user(842, name="Sender", username="sender_u")
    created = await harness.services.likes_service.like_user(sender.id, receiver.id)
    assert created.like_id is not None

    harness.clear()
    await harness.click(receiver.telegram_id, "menu:likes")
    _assert_no_internal_error(harness)
    assert _reply_labels(harness.messages[-1]) == [
        "1",
        "Cari Profil",
        "Menu Utama",
    ]
    assert _inline_buttons(harness.messages[-1]) == []

    harness.clear()
    await harness.send_message(receiver.telegram_id, "1")
    _assert_no_internal_error(harness)
    assert len(harness.photos) == 1
    assert _inline_buttons(harness.photos[0]) == []
    assert harness.photos[0].reply_markup is None
    profile_markup = harness.messages[-1].reply_markup
    from aiogram.types import ReplyKeyboardMarkup

    assert isinstance(profile_markup, ReplyKeyboardMarkup)
    assert [
        [button.text for button in row] for row in profile_markup.keyboard
    ] == [
        ["💗 Love", "👎 Pass"],
        ["↩️ Kembali ke Daftar"],
        ["🏠 Menu Utama"],
    ]
    assert "1" not in _reply_labels(harness.messages[-1])

    harness.clear()
    await harness.send_message(receiver.telegram_id, "↩️ Kembali ke Daftar")
    _assert_no_internal_error(harness)
    assert any("Likes You" in (m.text or "") for m in harness.messages)
    assert _reply_labels(harness.messages[-1]) == [
        "1",
        "Cari Profil",
        "Menu Utama",
    ]

    harness.clear()
    await harness.send_message(receiver.telegram_id, "1")
    harness.clear()
    await harness.send_message(receiver.telegram_id, "🏠 Menu Utama")
    _assert_no_internal_error(harness)
    assert any("Menu Utama" in (m.text or "") for m in harness.messages)
    assert _reply_labels(harness.messages[-1]) == [
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
    ]


async def test_incoming_like_profile_text_love_pass_and_repeated_press(
    harness: BotHarness, make_user
) -> None:
    from sqlalchemy import func, select

    from app.database.models import Pass

    receiver = await make_user(843, name="Receiver", username="receiver_u")
    love_sender = await make_user(844, name="Love Sender", username="love_u")
    pass_sender = await make_user(845, name="Pass Sender", username="pass_u")
    love_like = await harness.services.likes_service.like_user(
        love_sender.id, receiver.id
    )
    pass_like = await harness.services.likes_service.like_user(
        pass_sender.id, receiver.id
    )
    assert love_like.like_id is not None and pass_like.like_id is not None

    harness.clear()
    await harness.click(receiver.telegram_id, f"likes:view:{love_like.like_id}:0")
    harness.clear()
    await harness.send_message(receiver.telegram_id, "💗 Love")
    _assert_no_internal_error(harness)
    assert any("saling Love" in (m.text or "") for m in harness.messages)
    assert _reply_labels(harness.messages[-1]) == [
        "1",
        "Cari Profil",
        "Menu Utama",
    ]
    matches = await harness.services.matching_service.list_matches(receiver.id)
    assert len(matches) == 1
    assert await harness.services.likes_service.get_incoming_like(
        receiver.id, love_like.like_id
    ) is None

    harness.clear()
    await harness.send_message(receiver.telegram_id, "💗 Love")
    _assert_no_internal_error(harness)
    assert await harness.services.matching_service.list_matches(receiver.id) == matches
    assert not any("saling Love" in (m.text or "") for m in harness.messages)

    harness.clear()
    await harness.click(receiver.telegram_id, f"likes:view:{pass_like.like_id}:0")
    harness.clear()
    await harness.send_message(receiver.telegram_id, "👎 Pass")
    _assert_no_internal_error(harness)
    assert any("di-Pass" in (m.text or "") for m in harness.messages)
    assert _reply_labels(harness.messages[-1]) == ["Cari Profil", "Menu Utama"]
    assert await harness.services.likes_service.get_incoming_like(
        receiver.id, pass_like.like_id
    ) is None
    assert await harness.services.matching_service.list_matches(receiver.id) == matches

    harness.clear()
    await harness.send_message(receiver.telegram_id, "👎 Pass")
    _assert_no_internal_error(harness)
    async with harness.services.database.session_factory() as session:
        pass_count = (
            await session.execute(
                select(func.count(Pass.id)).where(
                    Pass.sender_id == receiver.id,
                    Pass.receiver_id == pass_sender.id,
                )
            )
        ).scalar_one()
    assert pass_count == 1


async def test_likes_menu_pagination(harness: BotHarness, make_user) -> None:
    receiver = await make_user(831, name="Receiver", username="receiver_u")
    senders = [
        await make_user(832 + index, name=f"S{index}", username=f"sender_{index}")
        for index in range(6)
    ]
    for sender in senders:
        await harness.services.likes_service.like_user(sender.id, receiver.id)

    harness.clear()
    await harness.click(receiver.telegram_id, "menu:likes")
    _assert_no_internal_error(harness)
    first = next(
        m for m in harness.messages if "Halaman 1/2" in (m.text or "")
    )
    assert _inline_buttons(first) == []
    assert _reply_labels(first) == [
        "1",
        "2",
        "3",
        "4",
        "5",
        "Lanjut ➡️",
        "Cari Profil",
        "Menu Utama",
    ]

    harness.clear()
    await harness.send_message(receiver.telegram_id, "Lanjut ➡️")
    _assert_no_internal_error(harness)
    second = next(
        m for m in harness.messages if "Halaman 2/2" in (m.text or "")
    )
    assert _inline_buttons(second) == []
    assert _reply_labels(second) == [
        "1",
        "⬅️ Kembali",
        "Cari Profil",
        "Menu Utama",
    ]

    harness.clear()
    await harness.send_message(receiver.telegram_id, "⬅️ Kembali")
    back_first = next(
        m for m in harness.messages if "Halaman 1/2" in (m.text or "")
    )
    assert _reply_labels(back_first)[:5] == ["1", "2", "3", "4", "5"]


async def test_approval_onboarding_resumes_without_public_fsm_state(
    harness: BotHarness,
) -> None:
    chat_id = 531
    user, _ = await _submit_pending_campus_outfit(harness, chat_id)
    await _approve_latest(harness, user.id)

    # The Admin Bot runs in a separate process and cannot set the Public Bot's
    # in-memory FSM state. It only sends the onboarding photo prompt.
    from app.bot.utils.profile_flow import send_onboarding_photo_prompt

    harness.clear()
    await send_onboarding_photo_prompt(harness.bot, chat_id, harness.services)
    assert "Lengkapi Profil" in harness.messages[-1].text
    assert "Kirim foto profil" in harness.messages[-1].text

    harness.clear()
    await harness.send_photo(chat_id, "photo-profile-531")
    _assert_no_internal_error(harness)
    assert "Pilih gender kamu:" in harness.messages[-1].text

    await harness.send_message(chat_id, "Perempuan")
    assert "nama" in harness.messages[-1].text.lower()


async def test_likes_you_view_with_and_without_note_and_actions(
    harness: BotHarness, make_user
) -> None:
    receiver = await make_user(851, name="Receiver", username="receiver_u")
    sender_with_note = await make_user(
        852,
        name="Sender Note",
        username="sender_note",
        photo_file_id="photo-note",
    )
    sender_without_note = await make_user(
        853,
        name="Sender Plain",
        username="sender_plain",
        photo_file_id="photo-plain",
    )
    note_like = await harness.services.likes_service.like_user(
        sender_with_note.id, receiver.id, note="Halo <i>Cantik</i>"
    )
    plain_like = await harness.services.likes_service.like_user(
        sender_without_note.id, receiver.id
    )
    assert note_like.like_id is not None and plain_like.like_id is not None

    harness.clear()
    await harness.click(receiver.telegram_id, "menu:likes")
    _assert_no_internal_error(harness)
    assert any("Likes You" in m.text for m in harness.messages)

    harness.clear()
    await harness.click(receiver.telegram_id, f"likes:view:{note_like.like_id}:0")
    _assert_no_internal_error(harness)
    assert len(harness.photos) == 1
    caption = harness.photos[0].caption or ""
    assert "Sender Note" in caption
    assert "Halo &lt;i&gt;Cantik&lt;/i&gt;" in caption

    harness.clear()
    await harness.click(receiver.telegram_id, f"likes:view:{plain_like.like_id}:0")
    _assert_no_internal_error(harness)
    caption = harness.photos[0].caption or ""
    assert "Sender Plain" in caption
    assert "Catatan dari pengirim" not in caption

    harness.clear()
    await harness.click(receiver.telegram_id, f"likes:pass:{plain_like.like_id}")
    _assert_no_internal_error(harness)
    harness.clear()
    await harness.click(receiver.telegram_id, f"likes:love:{note_like.like_id}")
    _assert_no_internal_error(harness)
    matches = await harness.services.matching_service.list_matches(receiver.id)
    assert len(matches) == 1
    assert matches[0].incoming_note == "Halo <i>Cantik</i>"


async def test_navigation_callbacks_do_not_delete_previous_messages(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(861, name="Nav Alice")
    harness.clear()
    await harness.click(alice.telegram_id, "menu:filters")
    await harness.click(alice.telegram_id, "menu:profile")
    await harness.click(alice.telegram_id, "menu:matches")
    await harness.click(alice.telegram_id, "menu:home")
    _assert_no_internal_error(harness)
    assert not any(
        isinstance(request, DeleteMessage)
        for request in harness.session.requests
    )
    assert any("Menu Utama" in m.text for m in harness.messages)
    assert harness.photos


@pytest.mark.parametrize(
    ("sender_preference", "receiver_preference"),
    [
        ("dating", "just_friend"),
        ("just_friend", "dating"),
        ("dating", "study_buddy"),
        ("study_buddy", "dating"),
        ("just_friend", "study_buddy"),
        ("study_buddy", "just_friend"),
        ("dating", "dating"),
        ("just_friend", "just_friend"),
        ("study_buddy", "study_buddy"),
    ],
)
async def test_likes_you_love_back_matches_for_all_preference_pairs(
    harness: BotHarness,
    make_user,
    sender_preference: str,
    receiver_preference: str,
) -> None:
    from sqlalchemy import func, select

    from app.database.models import Match

    sender = await make_user(
        8611,
        name="Sender",
        username="sender_u",
        preference=sender_preference,
    )
    receiver = await make_user(
        8612,
        name="Receiver",
        username="receiver_u",
        preference=receiver_preference,
    )
    await harness.services.discovery_service.update_filters(sender.id, preferences=[])
    sent = await harness.services.likes_service.like_user(sender.id, receiver.id)
    assert sent.new_like is True and sent.like_id is not None
    like_id = sent.like_id

    harness.clear()
    await harness.click(receiver.telegram_id, "menu:likes")
    _assert_no_internal_error(harness)
    assert _reply_labels(harness.messages[-1]) == ["1", "Cari Profil", "Menu Utama"]

    harness.clear()
    await harness.send_message(receiver.telegram_id, "1")
    _assert_no_internal_error(harness)
    assert len(harness.photos) == 1
    assert "Profil Like Masuk" in (harness.photos[0].caption or "")

    harness.clear()
    await harness.send_message(receiver.telegram_id, "💗 Love")
    _assert_no_internal_error(harness)
    assert any("saling Love" in (m.text or "") for m in harness.messages)
    assert not any(
        "Preferensi profil tidak sesuai" in (m.text or "") for m in harness.messages
    )

    matches = await harness.services.matching_service.list_matches(receiver.id)
    assert len(matches) == 1
    assert matches[0].status == "active"
    assert matches[0].other_user_id == sender.id
    assert matches[0].other_username == "sender_u"
    assert matches[0].chat_url == "https://t.me/sender_u"
    async with harness.services.database.session_factory() as session:
        match_count = (await session.execute(select(func.count(Match.id)))).scalar_one()
    assert match_count == 1
    assert (
        await harness.services.likes_service.get_incoming_like(receiver.id, like_id)
        is None
    )


async def test_likes_you_cross_preference_callback_love_is_idempotent(
    harness: BotHarness, make_user
) -> None:
    sender = await make_user(
        8621, name="Sender", username="sender_u", preference="dating"
    )
    receiver = await make_user(
        8622, name="Receiver", username="receiver_u", preference="just_friend"
    )
    await harness.services.discovery_service.update_filters(sender.id, preferences=[])
    sent = await harness.services.likes_service.like_user(sender.id, receiver.id)
    assert sent.like_id is not None

    harness.clear()
    await harness.click(receiver.telegram_id, f"likes:love:{sent.like_id}")
    _assert_no_internal_error(harness)
    assert any("saling Love" in (answer.text or "") for answer in harness.callback_answers)
    matches = await harness.services.matching_service.list_matches(receiver.id)
    assert len(matches) == 1 and matches[0].status == "active"

    harness.clear()
    await harness.click(receiver.telegram_id, f"likes:love:{sent.like_id}")
    _assert_no_internal_error(harness)
    assert any(
        "tidak berlaku" in (answer.text or "")
        for answer in harness.callback_answers
    )
    assert await harness.services.matching_service.list_matches(receiver.id) == matches
