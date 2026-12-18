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
    SendMessage,
    SendPhoto,
)
from aiogram.methods.base import TelegramMethod
from aiogram.types import (
    CallbackQuery,
    Chat,
    Message,
    PhotoSize,
    Update,
)
from aiogram.types import User as TgUser

from app.bot.container import build_services
from app.bot.dispatcher import create_dispatcher
from tests.conftest import ALLOWED_DOMAIN, RecordingEmailSender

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
        yield b""

    def _next_id(self) -> int:
        return next(self._ids)

    async def make_request(  # noqa: ASYNC109
        self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None
    ) -> Any:
        self.requests.append(method)
        now = datetime.now(UTC)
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

    async def send_message(self, chat_id: int, text: str) -> None:
        update_id = next(self._update_ids)
        message = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="private"),
            from_user=TgUser(id=chat_id, is_bot=False, first_name="Tester"),
            text=text,
        )
        await self.dispatcher.feed_update(self.bot, Update(update_id=update_id, message=message))

    async def send_photo(self, chat_id: int, file_id: str, *, file_size: int = 1024) -> None:
        update_id = next(self._update_ids)
        message = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="private"),
            from_user=TgUser(id=chat_id, is_bot=False, first_name="Tester"),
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

    async def click(self, chat_id: int, data: str) -> None:
        update_id = next(self._update_ids)
        user = TgUser(id=chat_id, is_bot=False, first_name="Tester")
        stub = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="private"),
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
def harness(migrated_database, settings, email_sender) -> BotHarness:
    from sqlalchemy.pool import NullPool

    from app.core.database import Database
    from tests.conftest import TEST_DATABASE_URL

    db = Database(TEST_DATABASE_URL, poolclass=NullPool)
    services = build_services(settings, database=db, email_sender=email_sender)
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
    storage = getattr(harness.dispatcher.storage, "storage", None)
    if isinstance(storage, dict):
        storage.clear()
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


async def test_start_registers_user_and_asks_for_email(harness: BotHarness) -> None:
    await harness.send_message(501, "/start")
    user = await harness.services.auth_service.get_user_by_telegram_id(501)
    assert user is not None
    assert user.email_verified is False
    assert harness.messages
    assert "email" in harness.messages[-1].text.lower()
    _assert_no_internal_error(harness)


async def test_full_registration_flow_with_preview_edit(
    harness: BotHarness, email_sender: RecordingEmailSender, settings, database
) -> None:
    chat_id = 502
    await harness.send_message(chat_id, "/start")
    await harness.send_message(chat_id, "User502@student.telmatch.id")

    assert len(email_sender.sent) == 1
    otp = email_sender.sent[0]["otp"]
    assert "user502@student.telmatch.id" == email_sender.sent[0]["to_email"]

    await harness.send_message(chat_id, otp)
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None and user.email_verified is True
    assert "foto" in harness.messages[-1].text.lower()

    await harness.send_photo(chat_id, "photo-large")
    await harness.click(chat_id, "wz:gender:M")
    await harness.send_message(chat_id, "  Budi   Santoso  ")
    await harness.click(chat_id, "wz:year:2023")
    await harness.click(chat_id, "wz:faculty:0")
    await harness.send_message(chat_id, "Halo, saya Budi.")
    await harness.click(chat_id, "wz:pref:dating")

    # Preview was sent as a photo
    assert any(p.caption and "Preview Profil" in p.caption for p in harness.photos)

    # Go back to edit name from preview
    await harness.click(chat_id, "wz:pick")
    await harness.click(chat_id, "wz:goto:name")
    await harness.send_message(chat_id, "Budi Baru")
    assert any(p.caption and "Budi Baru" in p.caption for p in harness.photos)

    harness.clear()
    await harness.click(chat_id, "wz:confirm")
    _assert_no_internal_error(harness)

    profile = await harness.services.profile_service.get_profile(user.id)
    assert profile is not None
    assert profile.photo_file_id == "photo-large"
    assert profile.gender == "M"
    assert profile.name == "Budi Baru"
    assert profile.academic_year == 2023
    assert profile.faculty == settings.faculties[0]
    assert profile.description == "Halo, saya Budi."
    assert profile.preference == "dating"
    assert any("berhasil dibuat" in m.text for m in harness.messages)
    assert any("Menu Utama" in m.text for m in harness.messages)


async def test_verification_rejects_wrong_domain_and_bad_otp(harness: BotHarness) -> None:
    chat_id = 503
    await harness.send_message(chat_id, "/start")
    await harness.send_message(chat_id, "someone@gmail.com")
    assert "domain" in harness.messages[-1].text.lower()

    await harness.send_message(chat_id, "user503@student.telmatch.id")
    await harness.send_message(chat_id, "000000")
    assert (
        "salah" in harness.messages[-1].text.lower() or "otp" in harness.messages[-1].text.lower()
    )
    _assert_no_internal_error(harness)


async def test_profile_edit_flow_and_settings_toggle(
    harness: BotHarness, make_user, database
) -> None:
    chat_id = 504
    user = await make_user(chat_id, name="Awal")
    harness.clear()

    await harness.click(chat_id, "menu:profile")
    assert harness.photos and "Profil Kamu" in (harness.photos[-1].caption or "")

    await harness.click(chat_id, "profile:edit")
    await harness.click(chat_id, "edit:name")
    await harness.send_message(chat_id, "Nama Baru")
    profile = await harness.services.profile_service.get_profile(user.id)
    assert profile is not None and profile.name == "Nama Baru"

    await harness.click(chat_id, "edit:gender")
    await harness.click(chat_id, "editval:gender:F")
    profile = await harness.services.profile_service.get_profile(user.id)
    assert profile is not None and profile.gender == "F"

    harness.clear()
    await harness.click(chat_id, "menu:settings")
    assert "Aktif" in harness.messages[-1].text
    await harness.click(chat_id, "settings:toggle_discovery")
    assert "Nonaktif" in harness.messages[-1].text
    updated = await harness.services.auth_service.get_user_by_id(user.id)
    assert updated is not None and updated.discovery_enabled is False
    _assert_no_internal_error(harness)


async def test_account_deletion_flow(harness: BotHarness, make_user) -> None:
    chat_id = 505
    await make_user(chat_id)
    await harness.click(chat_id, "menu:settings")
    await harness.click(chat_id, "settings:delete_ask")
    harness.clear()
    await harness.click(chat_id, "settings:delete_confirm")
    _assert_no_internal_error(harness)
    assert await harness.services.auth_service.get_user_by_telegram_id(chat_id) is None
    assert any("dihapus" in m.text for m in harness.messages)


async def test_verified_user_returning_does_not_receive_new_otp(
    harness: BotHarness, make_user, email_sender: RecordingEmailSender
) -> None:
    chat_id = 507
    user = await make_user(chat_id)
    assert user.email_verified is True
    assert len(email_sender.sent) == 1
    email_sender.sent.clear()

    storage = getattr(harness.dispatcher.storage, "storage", None)
    if isinstance(storage, dict):
        storage.clear()
    harness.clear()

    await harness.send_message(chat_id, "/start")
    assert email_sender.sent == []
    assert any("Menu Utama" in m.text for m in harness.messages)

    harness.clear()
    await harness.click(chat_id, "menu:profile")
    assert email_sender.sent == []
    returned = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert returned is not None
    assert returned.id == user.id
    assert returned.email_verified is True
    _assert_no_internal_error(harness)


async def test_verified_user_cannot_trigger_otp_via_callbacks(
    harness: BotHarness, make_user, email_sender: RecordingEmailSender
) -> None:
    from aiogram.fsm.storage.base import StorageKey

    from app.bot.states.registration import VerificationStates

    chat_id = 508
    await make_user(chat_id)
    assert len(email_sender.sent) == 1
    email_sender.sent.clear()

    harness.clear()
    await harness.click(chat_id, "verify:resend")
    assert email_sender.sent == []

    key = StorageKey(bot_id=harness.bot.id, chat_id=chat_id, user_id=chat_id)
    await harness.dispatcher.storage.set_state(key, VerificationStates.waiting_otp)
    await harness.dispatcher.storage.set_data(key, {"pending_email": f"user508@{ALLOWED_DOMAIN}"})
    harness.clear()
    await harness.click(chat_id, "verify:resend")
    assert email_sender.sent == []
    assert any("sudah terverifikasi" in (a.text or "") for a in harness.callback_answers)

    await harness.click(chat_id, "verify:change_email")
    harness.clear()
    await harness.send_message(chat_id, f"other508@{ALLOWED_DOMAIN}")
    assert email_sender.sent == []
    assert any("sudah terverifikasi" in m.text for m in harness.messages)
    _assert_no_internal_error(harness)


async def test_unverified_user_cannot_bypass_via_profile_wizard(
    harness: BotHarness, database
) -> None:
    from aiogram.fsm.storage.base import StorageKey

    from app.bot.states.registration import ProfileWizardStates

    chat_id = 510
    await harness.send_message(chat_id, "/start")
    user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert user is not None
    assert user.email_verified is False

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
    assert any("belum terverifikasi" in (a.text or "") for a in harness.callback_answers)
    assert await harness.services.profile_service.get_profile(user.id) is None
    refreshed = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert refreshed is not None
    assert refreshed.email_verified is False
    _assert_no_internal_error(harness)


async def test_deleted_user_reregistration_requires_new_otp(
    harness: BotHarness, make_user, email_sender: RecordingEmailSender
) -> None:
    chat_id = 509
    old_user = await make_user(chat_id)
    assert old_user.email_verified is True
    email_sender.sent.clear()

    await harness.click(chat_id, "settings:delete_confirm")
    assert await harness.services.auth_service.get_user_by_telegram_id(chat_id) is None

    storage = getattr(harness.dispatcher.storage, "storage", None)
    if isinstance(storage, dict):
        storage.clear()
    harness.clear()

    await harness.send_message(chat_id, "/start")
    new_user = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert new_user is not None
    assert new_user.id != old_user.id
    assert new_user.email is None
    assert new_user.email_verified is False
    assert email_sender.sent == []
    assert "email" in harness.messages[-1].text.lower()

    await harness.send_message(chat_id, f"user509@{ALLOWED_DOMAIN}")
    assert len(email_sender.sent) == 1
    otp = email_sender.sent[0]["otp"]
    await harness.send_message(chat_id, otp)

    verified = await harness.services.auth_service.get_user_by_telegram_id(chat_id)
    assert verified is not None
    assert verified.id == new_user.id
    assert verified.email_verified is True
    assert verified.email == f"user509@{ALLOWED_DOMAIN}"
    _assert_no_internal_error(harness)


async def test_discovery_like_match_notification_and_unmatch(
    harness: BotHarness, make_user, database
) -> None:
    alice = await make_user(601, name="Alice", photo_file_id="photo-alice")
    bob = await make_user(602, name="Bob", photo_file_id="photo-bob")
    harness.clear()

    await harness.click(alice.telegram_id, "menu:discover")
    assert harness.photos
    assert harness.photos[-1].photo == "photo-bob"
    assert "Bob" in (harness.photos[-1].caption or "")
    _assert_no_internal_error(harness)

    # Alice likes Bob: no match yet
    harness.clear()
    await harness.click(alice.telegram_id, f"disc:like:{bob.id}")
    assert await harness.services.matching_service.list_matches(alice.id) == []
    _assert_no_internal_error(harness)

    # Bob likes Alice: mutual match and both get notifications
    harness.clear()
    await harness.click(bob.telegram_id, f"disc:like:{alice.id}")
    _assert_no_internal_error(harness)
    matches = await harness.services.matching_service.list_matches(alice.id)
    assert len(matches) == 1
    match_id = matches[0].match_id
    notification_photos = [p for p in harness.photos if "It's a Match!" in (p.caption or "")]
    assert {int(p.chat_id) for p in notification_photos} == {alice.telegram_id, bob.telegram_id}
    alice_notice = next(p for p in notification_photos if int(p.chat_id) == alice.telegram_id)
    assert alice_notice.photo == "photo-bob"
    bob_notice = next(p for p in notification_photos if int(p.chat_id) == bob.telegram_id)
    assert bob_notice.photo == "photo-alice"

    # Duplicate like callback does not duplicate match or notification
    harness.clear()
    await harness.click(bob.telegram_id, f"disc:like:{alice.id}")
    assert not harness.photos
    assert len(await harness.services.matching_service.list_matches(alice.id)) == 1

    # Match list, detail, unmatch
    harness.clear()
    await harness.click(alice.telegram_id, "menu:matches")
    assert any("Bob" in m.text for m in harness.messages)
    harness.clear()
    await harness.click(alice.telegram_id, f"match:view:{match_id}")
    assert harness.photos and harness.photos[-1].photo == "photo-bob"
    await harness.click(alice.telegram_id, f"match:unmatch_ask:{match_id}")
    harness.clear()
    await harness.click(alice.telegram_id, f"match:unmatch:{match_id}")
    _assert_no_internal_error(harness)
    assert await harness.services.matching_service.list_matches(alice.id) == []


async def test_discovery_pass_and_block_flow(harness: BotHarness, make_user) -> None:
    alice = await make_user(611, name="Alice")
    bob = await make_user(612, name="Bob")
    harness.clear()

    await harness.click(alice.telegram_id, f"disc:pass:{bob.id}")
    _assert_no_internal_error(harness)
    # Bob must not appear again after pass
    harness.clear()
    await harness.click(alice.telegram_id, "menu:discover")
    assert not harness.photos
    assert any("Belum ada profil" in m.text for m in harness.messages)

    carol = await make_user(613, name="Carol")
    harness.clear()
    await harness.click(alice.telegram_id, f"disc:block:{carol.id}")
    _assert_no_internal_error(harness)
    # Blocking already-blocked user is idempotent
    assert await harness.services.moderation_service.block_user(alice.id, carol.id) is False


async def test_report_flow_with_description(harness: BotHarness, make_user, database) -> None:
    from sqlalchemy import select

    from app.database.models import Report

    alice = await make_user(621, name="Alice")
    bob = await make_user(622, name="Bob")
    harness.clear()

    await harness.click(alice.telegram_id, f"disc:report:{bob.id}")
    assert any("alasan laporan" in m.text.lower() for m in harness.messages)
    await harness.click(alice.telegram_id, f"rep:cat:{bob.id}:spam")
    await harness.send_message(alice.telegram_id, "Mengirim spam terus menerus")
    _assert_no_internal_error(harness)
    assert any("Laporan kamu telah dikirim" in m.text for m in harness.messages)

    async with database.session_factory() as session:
        report = (await session.execute(select(Report))).scalar_one()
    assert report.category == "spam"
    assert report.description == "Mengirim spam terus menerus"
    assert report.status == "open"


async def test_admin_commands_and_report_review(
    harness: BotHarness, make_user, moderation_service, email_sender
) -> None:
    admin_id = 999999
    alice = await make_user(631, name="Alice")
    bob = await make_user(632, name="Bob")
    report_id = await moderation_service.report_user(alice.id, bob.id, "spam", "spam")
    harness.clear()

    await harness.send_message(admin_id, "/admin")
    assert any(
        "Total pengguna: 2" in m.text or "Total pengguna:" in m.text for m in harness.messages
    )
    assert any("Laporan terbuka: 1" in m.text for m in harness.messages)

    harness.clear()
    await harness.click(admin_id, "admin:reports")
    assert any("Laporan #" in m.text for m in harness.messages)
    report_message = next(m for m in harness.messages if "Laporan #" in m.text)
    assert report_message.reply_markup is not None
    buttons = [
        button.callback_data
        for row in report_message.reply_markup.inline_keyboard
        for button in row
    ]
    assert f"adm:rv:{report_id}:ban" in buttons

    harness.clear()
    await harness.click(admin_id, f"adm:rv:{report_id}:ban")
    _assert_no_internal_error(harness)
    bob_user = await harness.services.auth_service.get_user_by_id(bob.id)
    assert bob_user is not None and bob_user.account_status == "banned"

    # Banned user blocked by middleware
    harness.clear()
    await harness.send_message(bob.telegram_id, "/start")
    assert any("ditangguhkan atau dibanned" in m.text for m in harness.messages)

    # Restore
    harness.clear()
    await harness.send_message(admin_id, f"/restore {bob.telegram_id}")
    _assert_no_internal_error(harness)
    bob_user = await harness.services.auth_service.get_user_by_id(bob.id)
    assert bob_user is not None and bob_user.account_status == "active"

    # Non-admin denied
    harness.clear()
    await harness.send_message(alice.telegram_id, "/admin")
    assert harness.messages[-1].text == "Akses ditolak."


async def test_menu_home_returns_to_main_menu(harness: BotHarness, make_user) -> None:
    chat_id = 506
    await make_user(chat_id)
    harness.clear()
    await harness.click(chat_id, "menu:home")
    _assert_no_internal_error(harness)
    assert any("Menu Utama" in m.text for m in harness.messages)
    assert harness.callback_answers


async def test_stale_callback_is_safely_answered(harness: BotHarness) -> None:
    await harness.click(700, "unknown:callback")
    assert harness.callback_answers
    assert "tidak berlaku" in (harness.callback_answers[-1].text or "")
