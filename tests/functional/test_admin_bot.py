from __future__ import annotations

import itertools
from datetime import UTC, datetime
from typing import Any

import pytest
import pytest_asyncio
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery,
    DeleteMessage,
    SendMessage,
    SendPhoto,
)
from aiogram.methods.base import TelegramMethod
from aiogram.types import (
    CallbackQuery,
    Chat,
    InlineKeyboardMarkup,
    Message,
    PhotoSize,
    ReplyKeyboardMarkup,
    Update,
)
from aiogram.types import User as TgUser
from sqlalchemy import select

from app.admin_bot.dispatcher import create_admin_dispatcher
from app.bot import create_bot
from app.bot.container import build_services
from app.database.models import AdminAuditLog, Report
from app.modules.verification.repository import VerificationRepository
from tests.conftest import (
    ADMIN_BOT_PASSWORD,
    ADMIN_TELEGRAM_ID,
    TEST_DATABASE_URL,
    _inline_buttons,
    _reply_labels,
)

pytestmark = pytest.mark.asyncio


class AdminFakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod[Any]] = []
        self._ids = itertools.count(5000)

    async def close(self) -> None:
        return None

    async def stream_content(  # noqa: ASYNC109
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ):
        yield b""

    async def make_request(  # noqa: ASYNC109
        self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None
    ) -> Any:
        self.requests.append(method)
        now = datetime.now(UTC)
        if isinstance(method, SendMessage):
            return Message(
                message_id=next(self._ids),
                date=now,
                chat=Chat(id=int(method.chat_id), type="private"),
                text=method.text,
            )
        if isinstance(method, SendPhoto):
            file_id = method.photo if isinstance(method.photo, str) else "input-file"
            return Message(
                message_id=next(self._ids),
                date=now,
                chat=Chat(id=int(method.chat_id), type="private"),
                caption=method.caption,
                photo=[
                    PhotoSize(
                        file_id=file_id,
                        file_unique_id="unique",
                        width=800,
                        height=800,
                    )
                ],
            )
        if isinstance(method, AnswerCallbackQuery):
            return True
        if isinstance(method, DeleteMessage):
            return True
        raise AssertionError(f"Unexpected Telegram method: {type(method).__name__}")

    @property
    def sent_messages(self) -> list[SendMessage]:
        return [item for item in self.requests if isinstance(item, SendMessage)]

    @property
    def sent_photos(self) -> list[SendPhoto]:
        return [item for item in self.requests if isinstance(item, SendPhoto)]

    @property
    def callback_answers(self) -> list[AnswerCallbackQuery]:
        return [
            item for item in self.requests if isinstance(item, AnswerCallbackQuery)
        ]

    def clear(self) -> None:
        self.requests.clear()


class AdminHarness:
    def __init__(
        self,
        admin_bot: Bot,
        notifier_bot: Bot,
        dispatcher: Dispatcher,
        admin_session: AdminFakeSession,
        notifier_session: AdminFakeSession,
        services,
    ) -> None:
        self.admin_bot = admin_bot
        self.notifier_bot = notifier_bot
        self.dispatcher = dispatcher
        self.admin_session = admin_session
        self.notifier_session = notifier_session
        self.services = services
        self._update_ids = itertools.count(1)

    def clear(self) -> None:
        self.admin_session.clear()
        self.notifier_session.clear()

    def _tg_user(self, telegram_id: int) -> TgUser:
        return TgUser(id=telegram_id, is_bot=False, first_name="AdminCheck")

    async def send_text(
        self,
        telegram_id: int,
        text: str,
        *,
        chat_type: str = "private",
    ) -> None:
        update_id = next(self._update_ids)
        message = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=telegram_id, type=chat_type),
            from_user=self._tg_user(telegram_id),
            text=text,
        )
        await self.dispatcher.feed_update(
            self.admin_bot, Update(update_id=update_id, message=message)
        )

    async def click(
        self,
        telegram_id: int,
        data: str,
        *,
        chat_type: str = "private",
    ) -> None:
        update_id = next(self._update_ids)
        user = self._tg_user(telegram_id)
        stub = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=telegram_id, type=chat_type),
            from_user=user,
            text="stub",
        )
        callback = CallbackQuery(
            id=str(update_id),
            from_user=user,
            chat_instance="admin-chat-instance",
            data=data,
            message=stub,
        )
        await self.dispatcher.feed_update(
            self.admin_bot, Update(update_id=update_id, callback_query=callback)
        )

    def last_admin_text(self) -> str:
        messages = self.admin_session.sent_messages
        assert messages, "expected an admin bot message"
        return messages[-1].text or ""

    def last_admin_photo_caption(self) -> str:
        photos = self.admin_session.sent_photos
        assert photos, "expected an admin bot photo"
        return photos[-1].caption or ""

    def last_admin_answer(self) -> str:
        answers = self.admin_session.callback_answers
        assert answers, "expected a callback answer"
        return answers[-1].text or ""

    def last_notification_text(self) -> str:
        messages = self.notifier_session.sent_messages
        assert messages, "expected a user notification"
        return messages[-1].text or ""

    async def login(
        self,
        telegram_id: int = ADMIN_TELEGRAM_ID,
        password: str = ADMIN_BOT_PASSWORD,
    ) -> None:
        await self.send_text(telegram_id, "/login")
        assert "Login Admin" in self.last_admin_text()
        await self.send_text(telegram_id, password)
        assert "Login berhasil" in self.last_admin_text()
        self.clear()


@pytest.fixture(scope="session")
def _admin_dispatcher(
    migrated_database, settings, tmp_path_factory
) -> Dispatcher:
    from sqlalchemy.pool import NullPool

    from app.core.database import Database
    from app.integrations.storage.file import PrivateFileStorage

    db = Database(TEST_DATABASE_URL, poolclass=NullPool)
    storage = PrivateFileStorage(tmp_path_factory.mktemp("admin_bot_bootstrap"))
    services = build_services(settings, database=db, storage=storage)
    notifier_bot = create_bot("123456:PUBLIC-TEST")
    notifier_bot.session = AdminFakeSession()
    return create_admin_dispatcher(services, notifier_bot)


@pytest_asyncio.fixture(autouse=True)
async def admin_harness(
    _admin_dispatcher: Dispatcher, database, settings, storage
) -> AdminHarness:
    services = build_services(settings, database=database, storage=storage)
    admin_session = AdminFakeSession()
    notifier_session = AdminFakeSession()
    admin_bot = create_bot("123456:ADMIN-TEST")
    admin_bot.session = admin_session
    notifier_bot = create_bot("123456:PUBLIC-TEST")
    notifier_bot.session = notifier_session
    _admin_dispatcher["app"] = services
    _admin_dispatcher["notifier_bot"] = notifier_bot
    _admin_dispatcher["admin_auth"].reset_state()
    memory = getattr(_admin_dispatcher.storage, "storage", None)
    if isinstance(memory, dict):
        memory.clear()
    return AdminHarness(
        admin_bot,
        notifier_bot,
        _admin_dispatcher,
        admin_session,
        notifier_session,
        services,
    )


async def test_admin_bot_denies_non_admin_and_non_private_chats(
    admin_harness: AdminHarness,
) -> None:
    await admin_harness.send_text(12345, "/menu")
    assert admin_harness.last_admin_text() == "Akses ditolak."

    await admin_harness.click(12345, "adm:dashboard")
    assert admin_harness.last_admin_answer() == "Akses ditolak."
    assert admin_harness.admin_session.sent_photos == []

    admin_harness.clear()
    await admin_harness.send_text(
        ADMIN_TELEGRAM_ID, "/menu", chat_type="group"
    )
    assert "chat pribadi" in admin_harness.last_admin_text()

    admin_harness.clear()
    await admin_harness.click(
        ADMIN_TELEGRAM_ID, "adm:dashboard", chat_type="group"
    )
    assert "chat pribadi" in admin_harness.last_admin_answer()


async def test_admin_bot_menu_dashboard_and_campus_outfit_review(
    admin_harness: AdminHarness,
    make_user,
    database,
) -> None:
    pending = await make_user(
        7101,
        name="Pending One",
        verify=False,
        pending_verification=True,
        create_profile=False,
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(pending.id)
    assert row is not None
    pending_verification_id = row.id

    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/menu")
    assert "Panel Admin TelMatch" in admin_harness.last_admin_text()

    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:dashboard")
    dashboard = admin_harness.last_admin_text()
    assert "Campus Outfit menunggu: 1" in dashboard
    assert "Campus Outfit disetujui: 0" in dashboard

    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:vfy:list:0")
    listing = admin_harness.last_admin_text()
    assert f"#{pending_verification_id}" in listing
    assert str(pending.telegram_id) in listing

    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:vfy:view:0:{pending_verification_id}"
    )
    assert admin_harness.last_admin_photo_caption().startswith(
        "<b>Pengajuan Campus Outfit #"
    )
    assert len(admin_harness.admin_session.sent_photos) == 1

    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:vfy:ok:{pending_verification_id}:0"
    )
    notification_texts = [
        message.text or ""
        for message in admin_harness.notifier_session.sent_messages
    ]
    assert any("disetujui" in text for text in notification_texts)
    assert any("Kirim foto profil" in text for text in notification_texts)
    assert all(
        message.chat_id == pending.telegram_id
        for message in admin_harness.notifier_session.sent_messages
    )
    async with database.session_factory() as session:
        approved_row = await VerificationRepository(session).get_by_id(
            pending_verification_id
        )
    assert approved_row is not None
    assert approved_row.status == "APPROVED"
    assert approved_row.storage_key is None

    pending_two = await make_user(
        7102,
        name="Pending Two",
        verify=False,
        pending_verification=True,
        create_profile=False,
    )
    async with database.session_factory() as session:
        second_row = await VerificationRepository(session).get_pending_for_user(
            pending_two.id
        )
    assert second_row is not None
    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:vfy:no:{second_row.id}:0"
    )
    assert "Kirim alasan penolakan" in admin_harness.last_admin_text()

    admin_harness.clear()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Foto buram <script>")
    assert "ditolak" in admin_harness.last_notification_text()
    assert "&lt;script&gt;" in admin_harness.last_notification_text()
    assert admin_harness.notifier_session.sent_messages[-1].chat_id == pending_two.telegram_id
    assert "Tidak ada pengajuan" in admin_harness.last_admin_text()
    async with database.session_factory() as session:
        rejected_row = await VerificationRepository(session).get_by_id(second_row.id)
    assert rejected_row is not None
    assert rejected_row.status == "REJECTED"
    assert rejected_row.rejection_reason == "Foto buram <script>"
    assert rejected_row.storage_key is None

    activity = await admin_harness.services.admin_service.list_recent_activity(
        ADMIN_TELEGRAM_ID
    )
    assert activity[0].action == "campus_outfit.reject"
    assert activity[1].action == "campus_outfit.approve"


async def test_admin_bot_report_users_and_activity_flows(
    admin_harness: AdminHarness,
    make_user,
    moderation_service,
    database,
) -> None:
    alice = await make_user(7201, name="Alice Reporter")
    bob = await make_user(7202, name="Bob Functional")
    report_id = await moderation_service.report_user(
        alice.id, bob.id, "spam", "Pesan spam"
    )
    await admin_harness.login()

    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:rep:list:open:0")
    assert f"#{report_id}" in admin_harness.last_admin_text()
    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:rep:view:open:0:{report_id}"
    )
    detail_text = admin_harness.last_admin_text()
    assert "Bob Functional" in detail_text
    assert "Pesan spam" in detail_text

    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:rep:act:suspend:open:0:{report_id}"
    )
    confirmation = admin_harness.last_admin_text()
    assert "Konfirmasi Suspend" in confirmation
    assert "Bob Functional" in confirmation
    assert admin_harness.last_admin_answer() == ""
    assert admin_harness.notifier_session.sent_messages == []

    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:rep:view:open:0:{report_id}"
    )
    assert f"Laporan #{report_id}" in admin_harness.last_admin_text()
    assert admin_harness.notifier_session.sent_messages == []
    async with database.session_factory() as session:
        report = await session.get(Report, report_id)
    assert report is not None and report.status == "open"

    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:rep:confirm:suspend:open:0:{report_id}"
    )
    assert "Konfirmasi Suspend" in admin_harness.last_admin_text()
    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:rep:do:suspend:open:0:{report_id}"
    )
    assert "ditangguhkan" in admin_harness.last_notification_text()
    assert "Ditindak" in admin_harness.last_admin_text()
    async with database.session_factory() as session:
        report = await session.get(Report, report_id)
    assert report is not None and report.status == "actioned"

    notification_count = len(admin_harness.notifier_session.sent_messages)
    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:rep:do:suspend:open:0:{report_id}"
    )
    assert "sudah ditinjau" in admin_harness.last_admin_answer()
    assert len(admin_harness.notifier_session.sent_messages) == notification_count

    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:usr:menu")
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:usr:search")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Bob Functional")
    results = admin_harness.last_admin_text()
    assert "Bob Functional" in results
    assert str(bob.telegram_id) in results

    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:usr:view:{bob.telegram_id}"
    )
    user_detail = admin_harness.last_admin_text()
    assert "Bob Functional" in user_detail
    assert "Ditangguhkan" in user_detail
    assert "Riwayat Laporan" in user_detail

    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:usr:confirm:ban:{bob.telegram_id}"
    )
    assert "Konfirmasi Ban" in admin_harness.last_admin_text()
    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:usr:do:ban:{bob.telegram_id}"
    )
    assert "dibanned" in admin_harness.last_notification_text()
    assert "Dibanned" in admin_harness.last_admin_text()

    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:usr:do:restore:{bob.telegram_id}"
    )
    assert "dipulihkan" in admin_harness.last_notification_text()
    assert "Aktif" in admin_harness.last_admin_text()

    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:activity:0")
    activity_text = admin_harness.last_admin_text()
    assert "Aktivitas Admin Terbaru" in activity_text
    assert "Pulihkan Pengguna" in activity_text
    assert "Ban Pengguna" in activity_text
    assert "Suspend via Laporan" in activity_text

    async with database.session_factory() as session:
        audit_rows = (
            await session.execute(select(AdminAuditLog))
        ).scalars().all()
    assert len(audit_rows) == 3


async def test_admin_bot_unknown_callback_falls_back(
    admin_harness: AdminHarness,
) -> None:
    await admin_harness.login()
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:does-not-exist")
    assert "tidak berlaku" in admin_harness.last_admin_answer()


async def test_admin_navigation_callbacks_keep_previous_messages(
    admin_harness: AdminHarness,
) -> None:
    await admin_harness.login()
    admin_harness.clear()
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:dashboard")
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:menu")
    assert not any(
        isinstance(request, DeleteMessage)
        for request in admin_harness.admin_session.requests
    )
    assert len(admin_harness.admin_session.sent_messages) == 2


async def test_admin_login_shows_descriptive_main_menu_and_feature_buttons(
    admin_harness: AdminHarness,
    make_user,
) -> None:
    await make_user(7501, name="Menu User")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/login")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_BOT_PASSWORD)

    menu_text = admin_harness.last_admin_text()
    assert "Login berhasil" in menu_text
    assert "Panel Admin TelMatch" in menu_text
    assert "Ketik angka 1-5" not in menu_text
    for label in (
        "Verifikasi",
        "Laporan",
        "Cari User",
        "Dashboard",
        "Aktivitas",
        "Logout",
    ):
        assert label in menu_text

    markup = admin_harness.admin_session.sent_messages[-1].reply_markup
    assert isinstance(markup, ReplyKeyboardMarkup)
    assert [
        [button.text for button in row] for row in markup.keyboard
    ] == [
        ["Verifikasi", "Laporan"],
        ["Cari User", "Dashboard"],
        ["Aktivitas", "Logout"],
    ]

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Dashboard")
    assert "Dashboard TelMatch" in admin_harness.last_admin_text()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Verifikasi")
    assert "Antrean Verifikasi Campus Outfit" in admin_harness.last_admin_text()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Laporan")
    assert "Laporan: Terbuka" in admin_harness.last_admin_text()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Cari User")
    assert "Manajemen Pengguna" in admin_harness.last_admin_text()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Aktivitas")
    assert "Aktivitas Admin Terbaru" in admin_harness.last_admin_text()

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Logout")
    assert "Logout berhasil" in admin_harness.last_admin_text()
    logout_markup = admin_harness.admin_session.sent_messages[-1].reply_markup
    assert isinstance(logout_markup, ReplyKeyboardMarkup)
    assert [
        button.text for row in logout_markup.keyboard for button in row
    ] == ["Login Admin"]


async def test_admin_bot_requires_login_logout_and_deletes_password_message(
    admin_harness: AdminHarness,
) -> None:
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/menu")
    assert "Kirim /login" in admin_harness.last_admin_text()

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/login")
    assert "Kirim kata sandi admin" in admin_harness.last_admin_text()
    admin_harness.clear()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_BOT_PASSWORD)
    assert "Login berhasil" in admin_harness.last_admin_text()
    assert any(
        isinstance(request, DeleteMessage)
        for request in admin_harness.admin_session.requests
    )

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/logout")
    assert "Logout berhasil" in admin_harness.last_admin_text()
    logout_markup = admin_harness.admin_session.sent_messages[-1].reply_markup
    assert isinstance(logout_markup, ReplyKeyboardMarkup)
    assert [
        button.text for row in logout_markup.keyboard for button in row
    ] == ["Login Admin"]
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/menu")
    assert "Kirim /login" in admin_harness.last_admin_text()


async def test_admin_bot_logout_button_ends_only_current_session(
    admin_harness: AdminHarness,
) -> None:
    from aiogram.types import ReplyKeyboardMarkup

    from app.admin_bot.keyboards import main_menu_keyboard

    keyboard = main_menu_keyboard()
    assert isinstance(keyboard, ReplyKeyboardMarkup)
    assert keyboard.keyboard[-1][-1].text == "Logout"

    await admin_harness.login()
    admin_harness.clear()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Logout")
    assert "Logout berhasil" in admin_harness.last_admin_text()
    assert "Kirim /login" in admin_harness.last_admin_text()
    logout_markup = admin_harness.admin_session.sent_messages[-1].reply_markup
    assert isinstance(logout_markup, ReplyKeyboardMarkup)
    assert [
        button.text for row in logout_markup.keyboard for button in row
    ] == ["Login Admin"]

    admin_harness.clear()
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:dashboard")
    assert "belum masuk" in admin_harness.last_admin_answer()
    assert admin_harness.admin_session.sent_photos == []

    await admin_harness.login()
    admin_harness.clear()
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:dashboard")
    assert "Dashboard TelMatch" in admin_harness.last_admin_text()


async def test_admin_bot_wrong_password_attempts_lock_login(
    admin_harness: AdminHarness,
) -> None:
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/login")
    for remaining in range(4, 0, -1):
        await admin_harness.send_text(ADMIN_TELEGRAM_ID, "wrong-password")
        assert f"Sisa percobaan: {remaining}" in admin_harness.last_admin_text()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "wrong-password")
    assert "Login dikunci" in admin_harness.last_admin_text()

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/login")
    assert "Terlalu banyak percobaan login" in admin_harness.last_admin_text()


async def test_admin_bot_main_menu_numeric_navigation(
    admin_harness: AdminHarness,
    make_user,
) -> None:
    await make_user(7301, name="Numeric User")
    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/menu")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "9")
    assert any(
        "Pilihan tidak dikenal" in (message.text or "")
        for message in admin_harness.admin_session.sent_messages
    )
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "1")
    assert "Dashboard TelMatch" in admin_harness.last_admin_text()
    assert "Total pengguna terdaftar: 1" in admin_harness.last_admin_text()


async def test_admin_logout_ends_session_and_blocks_old_callbacks(
    admin_harness: AdminHarness,
) -> None:
    await admin_harness.login()
    admin_harness.clear()
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:logout")
    assert admin_harness.last_admin_answer() == "Logout berhasil."
    assert "Kirim /login" in admin_harness.last_admin_text()

    # Callback lama setelah logout tidak boleh memberikan akses.
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:dashboard")
    assert "belum masuk" in admin_harness.last_admin_answer()
    assert admin_harness.admin_session.sent_photos == []

    # Login ulang kembali berfungsi.
    await admin_harness.login()
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:dashboard")
    assert "Dashboard TelMatch" in admin_harness.last_admin_text()


async def test_admin_unknown_message_shows_login_keyboard_when_not_logged_in(
    admin_harness: AdminHarness,
) -> None:
    from aiogram.types import ReplyKeyboardMarkup

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/menu")
    assert "Kirim /login" in admin_harness.last_admin_text()
    markup = admin_harness.admin_session.sent_messages[-1].reply_markup
    assert isinstance(markup, ReplyKeyboardMarkup)
    labels = [button.text for row in markup.keyboard for button in row]
    assert labels == ["Login Admin"]


async def test_admin_login_admin_replykeyboard_starts_login(admin_harness: AdminHarness) -> None:
    from aiogram.types import ReplyKeyboardMarkup

    # Not logged in: tombol ReplyKeyboard "Login Admin" memulai alur login.
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Login Admin")
    prompt = admin_harness.last_admin_text()
    assert "Kirim kata sandi admin" in prompt

    # Login tetap melalui mekanisme autentikasi yang sudah ada (kata sandi).
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_BOT_PASSWORD)
    assert "Login berhasil" in admin_harness.last_admin_text()
    assert any(
        isinstance(request, DeleteMessage)
        for request in admin_harness.admin_session.requests
    )

    # Menu setelah login menggunakan ReplyKeyboard berlabel fitur.
    menu_markup = admin_harness.admin_session.sent_messages[-1].reply_markup
    assert isinstance(menu_markup, ReplyKeyboardMarkup)
    menu_labels = [button.text for row in menu_markup.keyboard for button in row]
    assert menu_labels == ["Verifikasi", "Laporan", "Cari User", "Dashboard", "Aktivitas", "Logout"]


async def test_admin_input_prompts_hide_keyboard_and_keep_state_scoped(
    admin_harness: AdminHarness,
    make_user,
    database,
) -> None:
    pending = await make_user(
        7401,
        name="Prompt Pending",
        verify=False,
        pending_verification=True,
        create_profile=False,
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(pending.id)
    assert row is not None
    verification_id = row.id

    await admin_harness.login()
    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:vfy:no:{verification_id}:0"
    )
    messages = admin_harness.admin_session.sent_messages
    prompt = messages[-1]
    assert isinstance(prompt.reply_markup, ReplyKeyboardMarkup)
    assert [
        button.text
        for row_buttons in prompt.reply_markup.keyboard
        for button in row_buttons
    ] == ["Batal"]
    assert all(
        not isinstance(message.reply_markup, InlineKeyboardMarkup)
        for message in messages
    )

    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:vfy:list:0")
    restored = any(
        isinstance(message.reply_markup, ReplyKeyboardMarkup)
        and [
            button.text
            for row_buttons in message.reply_markup.keyboard
            for button in row_buttons
        ]
        == ["Verifikasi", "Laporan", "Cari User", "Dashboard", "Aktivitas", "Logout"]
        for message in admin_harness.admin_session.sent_messages
    )
    assert restored
    assert any(
        "Penolakan dibatalkan" in (message.text or "")
        for message in admin_harness.admin_session.sent_messages
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_by_id(verification_id)
    assert row is not None and row.status == "PENDING_REVIEW"

    admin_harness.clear()
    await admin_harness.click(
        ADMIN_TELEGRAM_ID, f"adm:vfy:no:{verification_id}:0"
    )
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Dashboard")
    assert "ditolak" in admin_harness.last_notification_text()
    assert "Dashboard" in admin_harness.last_notification_text()
    assert all(
        "Dashboard TelMatch" not in (message.text or "")
        for message in admin_harness.admin_session.sent_messages
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_by_id(verification_id)
    assert row is not None
    assert row.status == "REJECTED"
    assert row.rejection_reason == "Dashboard"

    admin_harness.clear()
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:usr:search")
    messages = admin_harness.admin_session.sent_messages
    search_prompt = messages[-1]
    assert isinstance(search_prompt.reply_markup, ReplyKeyboardMarkup)
    assert [
        button.text
        for row_buttons in search_prompt.reply_markup.keyboard
        for button in row_buttons
    ] == ["Batal"]
    assert all(
        not isinstance(message.reply_markup, InlineKeyboardMarkup)
        for message in messages
    )

    admin_harness.clear()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Dashboard")
    sent = admin_harness.admin_session.sent_messages
    assert any(
        "Hasil pencarian: Dashboard" in (message.text or "")
        for message in sent
    )
    assert all(
        "Total pengguna terdaftar" not in (message.text or "")
        for message in sent
    )
    result_messages = [
        message
        for message in sent
        if "Hasil pencarian: Dashboard" in (message.text or "")
    ]
    assert len(result_messages) == 1
    result_markup = result_messages[0].reply_markup
    assert isinstance(result_markup, ReplyKeyboardMarkup)
    result_labels = [
        button.text
        for row_buttons in result_markup.keyboard
        for button in row_buttons
    ]
    assert {"Cari Lagi", "Kembali ke Menu"} <= set(result_labels)
    assert "Dashboard" not in result_labels

    admin_harness.clear()
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:usr:search")
    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:usr:menu")
    sent = admin_harness.admin_session.sent_messages
    assert any(
        "Pencarian dibatalkan" in (message.text or "")
        for message in sent
    )
    assert any(
        isinstance(message.reply_markup, ReplyKeyboardMarkup)
        and [
            button.text
            for row_buttons in message.reply_markup.keyboard
            for button in row_buttons
        ]
        == ["Verifikasi", "Laporan", "Cari User", "Dashboard", "Aktivitas", "Logout"]
        for message in sent
    )


def _last_admin_screen(admin_harness: AdminHarness) -> SendMessage | SendPhoto:
    screens = [
        request
        for request in admin_harness.admin_session.requests
        if isinstance(request, (SendMessage, SendPhoto))
    ]
    assert screens, "expected an admin screen"
    return screens[-1]


async def test_admin_login_cancel_reply_keyboard(admin_harness: AdminHarness) -> None:
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "/login")
    prompt = _last_admin_screen(admin_harness)
    assert _reply_labels(prompt) == ["Batal Login"]
    assert _inline_buttons(prompt) == []

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Batal Login")
    cancelled = _last_admin_screen(admin_harness)
    assert "Login dibatalkan" in (cancelled.text or "")
    assert _reply_labels(cancelled) == ["Login Admin"]
    assert _inline_buttons(cancelled) == []

    await admin_harness.click(ADMIN_TELEGRAM_ID, "adm:dashboard")
    assert "belum masuk" in admin_harness.last_admin_answer()


async def test_admin_text_navigation_verification_reports_users_activity(
    admin_harness: AdminHarness,
    make_user,
    moderation_service,
    database,
) -> None:
    pending = await make_user(
        7402,
        name="Text Pending",
        verify=False,
        pending_verification=True,
        create_profile=False,
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(pending.id)
    assert row is not None
    verification_id = row.id

    reporter = await make_user(7403, name="Text Reporter")
    target = await make_user(7404, name="Text Target")
    report_id = await moderation_service.report_user(
        reporter.id, target.id, "spam", "Spam lewat teks"
    )

    await admin_harness.login()

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Verifikasi")
    queue = _last_admin_screen(admin_harness)
    assert "Antrean Verifikasi Campus Outfit" in (queue.text or "")
    assert _inline_buttons(queue) == []
    queue_labels = _reply_labels(queue)
    assert "1" in queue_labels
    assert "Segarkan" in queue_labels
    assert "Kembali ke Menu" in queue_labels

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "1")
    detail = _last_admin_screen(admin_harness)
    detail_text = getattr(detail, "text", None) or detail.caption or ""
    assert f"#{verification_id}" in detail_text
    assert _inline_buttons(detail) == []
    assert _reply_labels(detail) == ["Setujui", "Tolak", "Kembali ke Antrean"]

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Tolak")
    prompt = _last_admin_screen(admin_harness)
    assert "Kirim alasan penolakan" in (prompt.text or "")
    assert _reply_labels(prompt) == ["Batal"]
    assert _inline_buttons(prompt) == []

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Batal")
    queue_again = _last_admin_screen(admin_harness)
    assert "Antrean Verifikasi Campus Outfit" in (queue_again.text or "")
    async with database.session_factory() as session:
        unchanged = await VerificationRepository(session).get_by_id(verification_id)
    assert unchanged is not None and unchanged.status == "PENDING_REVIEW"

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "1")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Tolak")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Seragam tidak sesuai")
    assert "ditolak" in admin_harness.last_notification_text()
    queue_after_reject = _last_admin_screen(admin_harness)
    assert "Antrean Verifikasi Campus Outfit" in (queue_after_reject.text or "")
    assert _inline_buttons(queue_after_reject) == []
    async with database.session_factory() as session:
        rejected = await VerificationRepository(session).get_by_id(verification_id)
    assert rejected is not None and rejected.status == "REJECTED"
    assert rejected.rejection_reason == "Seragam tidak sesuai"

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Laporan")
    reports = _last_admin_screen(admin_harness)
    assert "Laporan:" in (reports.text or "")
    assert f"#{report_id}" in (reports.text or "")
    assert _inline_buttons(reports) == []
    report_labels = _reply_labels(reports)
    assert {"1", "Terbuka", "Ditindak", "Ditolak", "Kembali ke Menu"} <= set(
        report_labels
    )

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "1")
    report_detail = _last_admin_screen(admin_harness)
    assert f"Laporan #{report_id}" in (report_detail.text or "")
    assert _reply_labels(report_detail) == [
        "Suspend",
        "Ban",
        "Tolak",
        "Kembali ke Daftar",
    ]
    assert _inline_buttons(report_detail) == []

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Suspend")
    confirm = _last_admin_screen(admin_harness)
    assert "Konfirmasi Suspend" in (confirm.text or "")
    assert _reply_labels(confirm) == ["Ya, Suspend", "Batal"]
    assert _inline_buttons(confirm) == []

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Batal")
    restored = _last_admin_screen(admin_harness)
    assert f"Laporan #{report_id}" in (restored.text or "")
    assert _reply_labels(restored) == [
        "Suspend",
        "Ban",
        "Tolak",
        "Kembali ke Daftar",
    ]

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Tolak")
    dismissed = _last_admin_screen(admin_harness)
    assert f"Laporan #{report_id}" in (dismissed.text or "")
    assert "Ditolak" in (dismissed.text or "")
    assert _reply_labels(dismissed) == ["Kembali ke Daftar"]
    async with database.session_factory() as session:
        report = await session.get(Report, report_id)
    assert report is not None and report.status == "dismissed"

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Kembali ke Daftar")
    open_list = _last_admin_screen(admin_harness)
    assert "Laporan: Terbuka" in (open_list.text or "")
    assert f"#{report_id}" not in (open_list.text or "")

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Ditolak")
    dismissed_list = _last_admin_screen(admin_harness)
    assert "Laporan: Ditolak" in (dismissed_list.text or "")
    assert f"#{report_id}" in (dismissed_list.text or "")
    assert _inline_buttons(dismissed_list) == []

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Cari User")
    users_menu = _last_admin_screen(admin_harness)
    assert "Manajemen Pengguna" in (users_menu.text or "")
    assert _reply_labels(users_menu) == ["Cari Pengguna", "Kembali ke Menu"]
    assert _inline_buttons(users_menu) == []

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Cari Pengguna")
    search_prompt = _last_admin_screen(admin_harness)
    assert "Kirim Telegram ID" in (search_prompt.text or "")
    assert _reply_labels(search_prompt) == ["Batal"]
    assert _inline_buttons(search_prompt) == []

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Text Target")
    results = _last_admin_screen(admin_harness)
    assert "Hasil pencarian: Text Target" in (results.text or "")
    assert _reply_labels(results) == ["1", "Cari Lagi", "Kembali ke Menu"]
    assert _inline_buttons(results) == []

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "1")
    user_detail = _last_admin_screen(admin_harness)
    assert "Pengguna: Text Target" in (user_detail.text or "")
    assert _reply_labels(user_detail) == [
        "Suspend",
        "Ban",
        "Cari Pengguna",
        "Kembali ke Menu",
    ]
    assert _inline_buttons(user_detail) == []

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Suspend")
    user_confirm = _last_admin_screen(admin_harness)
    assert "Konfirmasi Suspend" in (user_confirm.text or "")
    assert _reply_labels(user_confirm) == ["Ya, Suspend", "Batal"]
    assert _inline_buttons(user_confirm) == []

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Batal")
    user_restored = _last_admin_screen(admin_harness)
    assert "Pengguna: Text Target" in (user_restored.text or "")
    assert "Aktif" in (user_restored.text or "")

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Kembali ke Menu")
    menu = _last_admin_screen(admin_harness)
    assert "Panel Admin TelMatch" in (menu.text or "")
    assert _reply_labels(menu) == [
        "Verifikasi",
        "Laporan",
        "Cari User",
        "Dashboard",
        "Aktivitas",
        "Logout",
    ]

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Aktivitas")
    activity = _last_admin_screen(admin_harness)
    assert "Aktivitas Admin Terbaru" in (activity.text or "")
    assert _inline_buttons(activity) == []
    assert "Kembali ke Menu" in _reply_labels(activity)
