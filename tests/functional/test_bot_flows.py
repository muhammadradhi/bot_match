from __future__ import annotations

import itertools
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest
import pytest_asyncio
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from aiogram.methods import (
    AnswerCallbackQuery,
    DeleteMessage,
    EditMessageText,
    GetFile,
    SendMessage,
    SendPhoto,
)
from aiogram.methods.base import TelegramMethod
from aiogram.types import (
    CallbackQuery,
    Chat,
    File,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    PhotoSize,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    Update,
)
from aiogram.types import User as TgUser

from app.bot.container import build_services
from app.bot.dispatcher import create_dispatcher
from app.core.exceptions import VerificationRequired
from app.integrations.storage.file import PrivateFileStorage
from app.modules.verification.repository import VerificationRepository
from tests.conftest import ADMIN_TELEGRAM_ID, TEST_DATABASE_URL, VALID_PHOTO_BYTES

pytestmark = pytest.mark.asyncio


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod[Any]] = []
        self._ids = itertools.count(1000)

    async def close(self) -> None:
        return None

    async def stream_content(  # noqa: ASYNC109
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncIterator[bytes]:
        yield VALID_PHOTO_BYTES

    def _next_id(self) -> int:
        return next(self._ids)

    async def make_request(  # noqa: ASYNC109
        self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None
    ) -> Any:
        self.requests.append(method)
        now = datetime.now(UTC)
        if isinstance(method, GetFile):
            return File(
                file_id=method.file_id,
                file_unique_id="unique-file",
                file_size=len(VALID_PHOTO_BYTES),
                file_path="photos/campus_outfit.jpg",
            )
        if isinstance(method, SendMessage):
            return Message(
                message_id=self._next_id(),
                date=now,
                chat=Chat(id=int(method.chat_id), type="private"),
                text=method.text,
            )
        if isinstance(method, SendPhoto):
            file_id = method.photo if isinstance(method.photo, str) else "input-file"
            return Message(
                message_id=self._next_id(),
                date=now,
                chat=Chat(id=int(method.chat_id), type="private"),
                caption=method.caption,
                photo=[PhotoSize(file_id=file_id, file_unique_id="uniq", width=800, height=800)],
            )
        if isinstance(method, AnswerCallbackQuery):
            return True
        if isinstance(method, DeleteMessage):
            return True
        if isinstance(method, EditMessageText):
            return Message(
                message_id=method.message_id if isinstance(method.message_id, int) else 1,
                date=now,
                chat=Chat(id=1, type="private"),
                text=method.text,
            )
        raise AssertionError(f"Unexpected Telegram method: {type(method).__name__}")


class BotHarness:
    def __init__(self, bot: Bot, dispatcher: Dispatcher, session: FakeSession, services) -> None:
        self.bot = bot
        self.dispatcher = dispatcher
        self.session = session
        self.services = services
        self._update_ids = itertools.count(1)
        self.usernames: dict[int, str] = {}

    def clear(self) -> None:
        self.session.requests.clear()

    @property
    def messages(self) -> list[SendMessage]:
        return [r for r in self.session.requests if isinstance(r, SendMessage)]

    @property
    def photos(self) -> list[SendPhoto]:
        return [r for r in self.session.requests if isinstance(r, SendPhoto)]

    @property
    def callback_answers(self) -> list[AnswerCallbackQuery]:
        return [r for r in self.session.requests if isinstance(r, AnswerCallbackQuery)]

    async def _tg_user(self, chat_id: int, username: str | None = None) -> TgUser:
        if username is not None:
            resolved = username or None
        else:
            resolved = self.usernames.get(chat_id)
            if resolved is None:
                user = await self.services.auth_service.get_user_by_telegram_id(chat_id)
                resolved = user.telegram_username if user is not None else None
        return TgUser(id=chat_id, is_bot=False, first_name="Tester", username=resolved)

    async def send_message(
        self,
        chat_id: int,
        text: str,
        *,
        username: str | None = None,
        chat_type: str = "private",
        chat_id_override: int | None = None,
    ) -> None:
        update_id = next(self._update_ids)
        message = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(
                id=chat_id_override if chat_id_override is not None else chat_id,
                type=chat_type,
            ),
            from_user=await self._tg_user(chat_id, username),
            text=text,
        )
        await self.dispatcher.feed_update(self.bot, Update(update_id=update_id, message=message))

    async def send_photo(
        self,
        chat_id: int,
        file_id: str,
        *,
        file_size: int = 1024,
        username: str | None = None,
    ) -> None:
        update_id = next(self._update_ids)
        message = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="private"),
            from_user=await self._tg_user(chat_id, username),
            photo=[
                PhotoSize(file_id="small-id", file_unique_id="small", width=90, height=90),
                PhotoSize(
                    file_id=file_id,
                    file_unique_id="large",
                    width=800,
                    height=800,
                    file_size=file_size,
                ),
            ],
        )
        await self.dispatcher.feed_update(self.bot, Update(update_id=update_id, message=message))

    async def click(
        self,
        chat_id: int,
        data: str,
        *,
        username: str | None = None,
        chat_type: str = "private",
        chat_id_override: int | None = None,
    ) -> None:
        update_id = next(self._update_ids)
        user = await self._tg_user(chat_id, username)
        stub = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(
                id=chat_id_override if chat_id_override is not None else chat_id,
                type=chat_type,
            ),
            from_user=user,
            text="stub",
        )
        callback = CallbackQuery(
            id=str(update_id),
            from_user=user,
            chat_instance="test-chat-instance",
            data=data,
            message=stub,
        )
        await self.dispatcher.feed_update(
            self.bot, Update(update_id=update_id, callback_query=callback)
        )


@pytest.fixture(scope="session")
def harness(migrated_database, settings, tmp_path_factory) -> BotHarness:
    from sqlalchemy.pool import NullPool

    from app.core.database import Database

    db = Database(TEST_DATABASE_URL, poolclass=NullPool)
    storage = PrivateFileStorage(tmp_path_factory.mktemp("campus_outfit_harness"))
    services = build_services(settings, database=db, storage=storage)
    session = FakeSession()
    bot = Bot(
        token="123456:TEST-TOKEN",
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = create_dispatcher(services)
    return BotHarness(bot, dispatcher, session, services)


@pytest_asyncio.fixture(autouse=True)
async def _reset_functional_state(database, harness: BotHarness) -> AsyncIterator[None]:
    harness.clear()
    memory = getattr(harness.dispatcher.storage, "storage", None)
    if isinstance(memory, dict):
        memory.clear()
    root = harness.services.storage._root
    if root.exists():
        for path in root.iterdir():
            if path.is_file():
                path.unlink()
    yield


def _all_sent_text(harness: BotHarness) -> str:
    parts: list[str] = []
    for request in harness.session.requests:
        if isinstance(request, SendMessage) and request.text:
            parts.append(request.text)
        if isinstance(request, SendPhoto) and request.caption:
            parts.append(request.caption)
        if isinstance(request, AnswerCallbackQuery) and request.text:
            parts.append(request.text)
    return "\n".join(parts)


def _assert_no_internal_error(harness: BotHarness) -> None:
    assert "Terjadi kesalahan" not in _all_sent_text(harness)


def _reply_labels(request: SendMessage | SendPhoto) -> list[str]:
    markup = getattr(request, "reply_markup", None)
    if isinstance(markup, ReplyKeyboardMarkup):
        return [button.text for row in markup.keyboard for button in row]
    return []


def _inline_buttons(request: SendMessage | SendPhoto) -> list[InlineKeyboardButton]:
    markup = getattr(request, "reply_markup", None)
    if isinstance(markup, InlineKeyboardMarkup):
        return [button for row in markup.inline_keyboard for button in row]
    return []


def _has_remove_keyboard(request: SendMessage | SendPhoto) -> bool:
    return isinstance(getattr(request, "reply_markup", None), ReplyKeyboardRemove)


async def _latest_verification(harness: BotHarness, user_id: int):
    async with harness.services.database.session_factory() as session:
        return await VerificationRepository(session).get_latest(user_id)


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
    assert _reply_labels(harness.messages[-1]) == []
    status = await harness.services.verification_service.get_status(user.id)
    assert status is not None and status.status == "PENDING_REVIEW"

    harness.clear()
    await harness.send_message(chat_id, "/start")
    assert "Status Verifikasi" in harness.messages[-1].text
    assert "Sedang diperiksa" in harness.messages[-1].text
    assert all(
        button.callback_data != "menu:home"
        for button in _inline_buttons(harness.messages[-1])
    )

    harness.clear()
    await harness.click(chat_id, "verify:start")
    assert any("masih diperiksa" in (answer.text or "") for answer in harness.callback_answers)
    assert any("Sedang diperiksa" in m.text for m in harness.messages)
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
    assert _has_remove_keyboard(harness.messages[-1])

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
    assert any(_has_remove_keyboard(m) for m in harness.messages)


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
    callbacks = {button.callback_data for button in _inline_buttons(harness.messages[-1])}
    assert "verify:start" in callbacks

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

    await harness.click(chat_id, "verify:start")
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

    await harness.click(chat_id, "profile:edit")
    assert any("Edit Profil" in m.text for m in harness.messages)

    await harness.click(chat_id, "edit:name")
    assert "Batal" in _reply_labels(harness.messages[-1])
    await harness.send_message(chat_id, "Nama Baru")
    profile = await harness.services.profile_service.get_profile(user.id)
    assert profile is not None and profile.name == "Nama Baru"
    assert any("Ringkasan perubahan: Nama: Nama Baru" in m.text for m in harness.messages)
    assert any(_has_remove_keyboard(m) for m in harness.messages)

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
    assert "Aktif" in harness.messages[-1].text
    await harness.click(chat_id, "settings:toggle_discovery")
    assert "Nonaktif" in harness.messages[-1].text
    updated = await harness.services.auth_service.get_user_by_id(user.id)
    assert updated is not None and updated.discovery_enabled is False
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
    assert _has_remove_keyboard(harness.messages[-2])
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
    labels = [button.text for button in _inline_buttons(candidate_photo)]
    assert "💗 Love" in labels
    assert "👎 Pass" in labels
    assert "💌 Love + Note" in labels
    primary = [
        label
        for label in labels
        if label in {"💗 Love", "👎 Pass", "💌 Love + Note"}
    ]
    assert len(primary) == 3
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
    detail_photo = harness.photos[-1]
    assert detail_photo.photo == "photo-bob"
    assert "Username Telegram: @bob_user" in (detail_photo.caption or "")
    buttons = _inline_buttons(detail_photo)
    assert not any(
        button.callback_data and button.callback_data.startswith("match:consent")
        for button in buttons
    )
    assert [
        button.url for button in buttons if button.url
    ] == ["https://t.me/bob_user"]

    await harness.click(alice.telegram_id, f"match:unmatch_ask:{match_id}")
    harness.clear()
    await harness.click(alice.telegram_id, f"match:unmatch:{match_id}")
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
    assert _has_remove_keyboard(harness.messages[-2])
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
    await harness.send_message(alice.telegram_id, "9")
    assert any("Pilihan tidak dikenal" in (m.text or "") for m in harness.messages)
    assert harness.photos == []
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
    assert await harness.services.auth_service.get_user_by_telegram_id(chat_later) is None
    assert _has_remove_keyboard(harness.messages[-1])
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
    assert await harness.services.auth_service.get_user_by_telegram_id(chat_id) is None
    assert _has_remove_keyboard(harness.messages[-1])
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
    buttons = _inline_buttons(notification)
    assert [button.callback_data for button in buttons] == [
        f"adm:vfy:view:0:{verification.id}",
        "adm:vfy:list:0",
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
    assert [
        button.url for button in _inline_buttons(initial) if button.url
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
    assert [
        button.url for button in _inline_buttons(updated) if button.url
    ] == ["https://t.me/bob_renamed"]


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
    assert "Total: 6" in second_page.text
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
    detail = harness.photos[-1]
    assert "Detail Pengguna Diblokir" in (detail.caption or "")
    assert "Daftar Blokir" not in (detail.caption or "")
    detail_buttons = _inline_buttons(detail)
    assert any(
        button.callback_data and button.callback_data.startswith("blocks:unblock_ask:")
        for button in detail_buttons
    )
    assert any(button.callback_data == "blocks:page:1" for button in detail_buttons)
    assert any(button.callback_data == "menu:home" for button in detail_buttons)

    ask_button = next(
        button
        for button in detail_buttons
        if button.callback_data and button.callback_data.startswith("blocks:unblock_ask:")
    )
    harness.clear()
    await harness.click(alice.telegram_id, ask_button.callback_data)
    confirmation = harness.photos[-1]
    assert "Konfirmasi Buka Blokir" in (confirmation.caption or "")
    labels = [button.text for button in _inline_buttons(confirmation)]
    assert "Konfirmasi Unblock" in labels
    assert "Batal" in labels
    cancel_button = next(
        button for button in _inline_buttons(confirmation) if button.text == "Batal"
    )
    harness.clear()
    await harness.click(alice.telegram_id, cancel_button.callback_data)
    assert "Detail Pengguna Diblokir" in (harness.photos[-1].caption or "")

    detail_buttons = _inline_buttons(harness.photos[-1])
    ask_button = next(
        button
        for button in detail_buttons
        if button.callback_data and button.callback_data.startswith("blocks:unblock_ask:")
    )
    harness.clear()
    await harness.click(alice.telegram_id, ask_button.callback_data)
    confirm_button = next(
        button
        for button in _inline_buttons(harness.photos[-1])
        if button.text == "Konfirmasi Unblock"
    )
    harness.clear()
    await harness.click(alice.telegram_id, confirm_button.callback_data)
    assert any("Blokir terhadap" in m.text for m in harness.messages)
    assert "Halaman 1/1" in harness.messages[-1].text
    assert "Total: 5" in harness.messages[-1].text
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
    assert [b.callback_data for b in _inline_buttons(harness.messages[-1])] == [
        "username:check"
    ]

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
    await harness.click(chat_id, "username:check", username="")
    assert any(
        "belum terdeteksi" in (answer.text or "")
        for answer in harness.callback_answers
    )
    assert any(
        "Username Telegram Dibutuhkan" in (m.text or "")
        for m in harness.messages
    )

    harness.clear()
    await harness.click(chat_id, "username:check", username="Now_Set")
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
    buttons = _inline_buttons(prompt)
    assert [b.text for b in buttons] == ["💗 Mau lihat", "🙈 Ngga dulu"]
    view_data = buttons[0].callback_data or ""
    assert view_data == buttons[0].callback_data
    assert view_data.startswith("likes:view:") and view_data.endswith(":0")
    like_id = int(view_data.split(":")[2])
    assert buttons[1].callback_data == f"likes:nope:{like_id}"

    harness.clear()
    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")
    assert [m for m in harness.messages if int(m.chat_id) == bob.telegram_id] == []

    harness.clear()
    await harness.click(bob.telegram_id, view_data)
    _assert_no_internal_error(harness)
    assert len(harness.photos) == 1
    caption = harness.photos[0].caption or ""
    assert "Profil Like Masuk" in caption
    assert "Alice" in caption
    assert "alice_user" not in caption
    profile_buttons = _inline_buttons(harness.photos[0])
    assert [b.text for b in profile_buttons] == ["💗 Love", "👎 Pass", "⬅️ Kembali"]
    assert profile_buttons[0].callback_data == f"likes:love:{like_id}"
    assert profile_buttons[1].callback_data == f"likes:pass:{like_id}"
    assert profile_buttons[2].callback_data == "likes:page:0"

    harness.clear()
    await harness.click(bob.telegram_id, f"likes:nope:{like_id}")
    assert any(
        "tetap tersimpan" in (answer.text or "")
        for answer in harness.callback_answers
    )
    incoming = await harness.services.likes_service.get_incoming_like(
        bob.id, like_id
    )
    assert incoming is not None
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
    assert any(
        view_data == button.callback_data
        for message in harness.messages
        for button in _inline_buttons(message)
    )
    assert await harness.services.likes_service.get_incoming_like(
        bob.id, like_id
    ) is not None

    harness.clear()
    await harness.click(bob.telegram_id, view_data)
    _assert_no_internal_error(harness)
    assert len(harness.photos) == 1
    assert "Profil Like Masuk" in (harness.photos[0].caption or "")
    assert await harness.services.likes_service.get_incoming_like(
        bob.id, like_id
    ) is not None

    harness.clear()
    await harness.click(bob.telegram_id, f"likes:love:{like_id}")
    _assert_no_internal_error(harness)
    assert any(
        "saling Love" in (answer.text or "")
        for answer in harness.callback_answers
    )
    matches = await harness.services.matching_service.list_matches(bob.id)
    assert len(matches) == 1 and matches[0].status == "active"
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
    first_buttons = _inline_buttons(first)
    view_buttons = [
        b for b in first_buttons if (b.callback_data or "").startswith("likes:view:")
    ]
    assert len(view_buttons) == 5
    page_buttons = [
        b for b in first_buttons if (b.callback_data or "").startswith("likes:page:")
    ]
    assert [b.callback_data for b in page_buttons] == ["likes:page:1"]
    assert page_buttons[0].text == "Lanjut ➡️"

    harness.clear()
    await harness.click(receiver.telegram_id, "likes:page:1")
    _assert_no_internal_error(harness)
    second = next(
        m for m in harness.messages if "Halaman 2/2" in (m.text or "")
    )
    second_buttons = _inline_buttons(second)
    second_views = [
        b for b in second_buttons if (b.callback_data or "").startswith("likes:view:")
    ]
    assert len(second_views) == 1
    second_page_buttons = [
        b for b in second_buttons if (b.callback_data or "").startswith("likes:page:")
    ]
    assert [b.callback_data for b in second_page_buttons] == ["likes:page:0"]
    assert second_page_buttons[0].text == "⬅️ Kembali"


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
