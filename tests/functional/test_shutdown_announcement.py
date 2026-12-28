"""Functional tests for Shutdown Announcement via the Admin Bot."""

from __future__ import annotations

import itertools
from datetime import UTC, datetime
from typing import Any

import pytest
import pytest_asyncio
from aiogram import Bot
from aiogram.types import Chat, Message, Update
from aiogram.types import User as TgUser

from app.admin_bot.handlers.shutdown import ADMIN_MENU_SHUTDOWN_LABEL
from app.bot import create_bot
from app.bot.container import AppServices, build_services
from app.core.config import Settings
from app.core.database import Database
from app.modules.authentication.service import AuthenticationService
from tests.conftest import ADMIN_BOT_PASSWORD, ADMIN_TELEGRAM_ID
from tests.functional.test_admin_bot import AdminFakeSession


@pytest.fixture
def shutdown_settings(settings: Settings) -> Settings:
    return settings


@pytest_asyncio.fixture
async def admin_harness(
    admin_dispatcher: Any,
    database: Database,
    settings: Settings,
    storage: Any,
) -> Any:
    services = build_services(settings, database=database, storage=storage)

    admin_session = AdminFakeSession()
    notifier_session = AdminFakeSession()
    admin_bot = create_bot("123456:ADMIN-TEST")
    admin_bot.session = admin_session
    notifier_bot = create_bot("123456:PUBLIC-TEST")
    notifier_bot.session = notifier_session

    admin_dispatcher["app"] = services
    admin_dispatcher["notifier_bot"] = notifier_bot
    admin_dispatcher["admin_auth"].reset_state()

    memory = getattr(admin_dispatcher.storage, "storage", None)
    if isinstance(memory, dict):
        memory.clear()

    return AdminHarness(
        admin_bot=admin_bot,
        notifier_bot=notifier_bot,
        dispatcher=admin_dispatcher,
        admin_session=admin_session,
        notifier_session=notifier_session,
        services=services,
    )


class AdminHarness:
    def __init__(
        self,
        admin_bot: Bot,
        notifier_bot: Bot,
        dispatcher: Any,
        admin_session: AdminFakeSession,
        notifier_session: AdminFakeSession,
        services: AppServices,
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

    async def send_text(self, telegram_id: int, text: str) -> None:
        update_id = next(self._update_ids)
        message = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=telegram_id, type="private"),
            from_user=self._tg_user(telegram_id),
            text=text,
        )
        await self.dispatcher.feed_update(
            self.admin_bot, Update(update_id=update_id, message=message)
        )

    def last_admin_text(self) -> str:
        messages = self.admin_session.sent_messages
        assert messages, "expected an admin bot message"
        return messages[-1].text or ""

    def notifier_texts(self) -> list[str]:
        return [m.text or "" for m in self.notifier_session.sent_messages]

    def notifier_recipients(self) -> list[int]:
        return [int(m.chat_id) for m in self.notifier_session.sent_messages]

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

    async def make_user(self, telegram_id: int) -> None:
        auth_service: AuthenticationService = self.services.auth_service
        await auth_service.get_or_create_user(telegram_id)


async def test_admin_can_open_shutdown_announcement(admin_harness: Any) -> None:
    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    text = admin_harness.last_admin_text()
    assert "Pengumuman Shutdown TelMatch" in text
    assert "Maintenance" in text
    assert "Offline Mode" in text


async def test_admin_can_choose_maintenance(admin_harness: Any) -> None:
    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Maintenance")
    text = admin_harness.last_admin_text()
    assert "Pratinjau: Pengumuman Pemeliharaan TelMatch" in text
    assert "Layanan TelMatch sedang dalam pemeliharaan sementara" in text
    assert "Ya, Kirim Pengumuman" in text


async def test_admin_can_choose_offline_mode(admin_harness: Any) -> None:
    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Offline Mode")
    text = admin_harness.last_admin_text()
    assert "Pratinjau: TelMatch Tidak Tersedia" in text
    assert "Layanan TelMatch sedang tidak dapat diakses" in text


async def test_preview_matches_template(admin_harness: Any) -> None:
    from app.core.constants import shutdown_maintenance_content

    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Maintenance")
    text = admin_harness.last_admin_text()
    assert shutdown_maintenance_content() in text


async def test_canceling_preview_does_not_send(admin_harness: Any) -> None:
    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Maintenance")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Batal")
    text = admin_harness.last_admin_text()
    assert "Pengumuman dibatalkan" in text
    assert admin_harness.notifier_session.sent_messages == []


async def test_without_explicit_confirmation_broadcast_not_run(
    admin_harness: Any,
) -> None:
    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Maintenance")
    assert admin_harness.notifier_session.sent_messages == []


async def test_non_admin_cannot_open_shutdown_announcement(admin_harness: Any) -> None:
    await admin_harness.make_user(555555555)
    await admin_harness.send_text(555555555, ADMIN_MENU_SHUTDOWN_LABEL)
    text = admin_harness.last_admin_text()
    assert "Akses ditolak" in text
    assert admin_harness.notifier_session.sent_messages == []


async def test_broadcast_sends_to_all_registered_users(
    admin_harness: Any,
) -> None:
    await admin_harness.login()
    for telegram_id in [9001, 9002, 9003]:
        await admin_harness.make_user(telegram_id)

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Maintenance")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Ya, Kirim Pengumuman")

    report_text = admin_harness.last_admin_text()
    assert "Laporan Pengumuman Shutdown" in report_text
    assert "Total target: 3" in report_text
    assert "Berhasil terkirim: 3" in report_text
    assert "Gagal terkirim: 0" in report_text

    recipients = admin_harness.notifier_recipients()
    assert sorted(recipients) == [9001, 9002, 9003]
    for text_ in admin_harness.notifier_texts():
        assert "TelMatch Sedang Pemeliharaan" in text_


async def test_broadcast_uses_public_bot_notifier_session(
    admin_harness: Any,
) -> None:
    await admin_harness.login()
    await admin_harness.make_user(9101)

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Offline Mode")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Ya, Kirim Pengumuman")

    assert len(admin_harness.notifier_session.sent_messages) == 1
    assert "Laporan Pengumuman Shutdown" in admin_harness.last_admin_text()
    for text_ in admin_harness.notifier_texts():
        assert "TelMatch Tidak Tersedia" in text_


async def test_shutdown_announcement_requires_admin_login(
    admin_harness: Any,
) -> None:
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    text = admin_harness.last_admin_text()
    assert "Kirim /login" in text or "Sesi admin belum masuk" in text
    assert admin_harness.notifier_session.sent_messages == []


async def test_canceling_type_selection_does_not_send(
    admin_harness: Any,
) -> None:
    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Batal")
    assert "Panel Admin TelMatch" in admin_harness.last_admin_text()
    assert admin_harness.notifier_session.sent_messages == []


async def test_broadcast_targets_new_start_and_incomplete_users(
    admin_harness: Any,
    harness: Any,
    make_user: Any,
) -> None:
    await harness.send_message(9501, "/start", username="brand_new")
    assert await harness.services.auth_service.get_user_by_telegram_id(9501) is not None
    # No consent, no profile.
    await admin_harness.make_user(9502)
    # Pending verification, no profile.
    await make_user(
        9503,
        verify=False,
        pending_verification=True,
        create_profile=False,
    )
    # Approved verification but no profile yet.
    await make_user(9504, verify=True, create_profile=False)
    # Fully verified user with a profile.
    await make_user(9505)

    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Maintenance")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Ya, Kirim Pengumuman")

    report_text = admin_harness.last_admin_text()
    assert "Total target: 5" in report_text
    assert "Berhasil terkirim: 5" in report_text
    assert "Gagal terkirim: 0" in report_text
    recipients = admin_harness.notifier_recipients()
    assert sorted(recipients) == [9501, 9502, 9503, 9504, 9505]
    assert len(recipients) == len(set(recipients))


async def test_broadcast_is_sent_by_public_bot_not_admin_bot(
    admin_harness: Any,
) -> None:
    await admin_harness.login()
    await admin_harness.make_user(9511)
    await admin_harness.make_user(9512)

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Maintenance")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Ya, Kirim Pengumuman")

    assert sorted(admin_harness.notifier_recipients()) == [9511, 9512]
    admin_messages = admin_harness.admin_session.sent_messages
    assert admin_messages
    assert all(int(message.chat_id) == ADMIN_TELEGRAM_ID for message in admin_messages)
    assert all(
        "TelMatch Sedang Pemeliharaan" not in (message.text or "")
        for message in admin_messages
        if "Pratinjau" not in (message.text or "")
    )


async def test_broadcast_failure_on_one_recipient_reports_actual_result(
    admin_harness: Any,
    monkeypatch,
) -> None:
    from aiogram.exceptions import TelegramAPIError
    from aiogram.methods import SendMessage

    await admin_harness.make_user(9521)
    await admin_harness.make_user(9522)
    await admin_harness.login()

    original_make_request = admin_harness.notifier_session.make_request

    async def failing_make_request(bot, method, timeout=None):
        if isinstance(method, SendMessage) and int(method.chat_id) == 9522:
            raise TelegramAPIError(method=method, message="blocked")
        return await original_make_request(bot, method, timeout)

    monkeypatch.setattr(
        admin_harness.notifier_session,
        "make_request",
        failing_make_request,
    )

    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Offline Mode")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Ya, Kirim Pengumuman")

    report_text = admin_harness.last_admin_text()
    assert "Total target: 2" in report_text
    assert "Berhasil terkirim: 1" in report_text
    assert "Gagal terkirim: 1" in report_text
    assert admin_harness.notifier_recipients() == [9521]


async def test_functional_recovery_after_shutdown_runs_once(
    admin_harness: Any,
) -> None:
    from app.core.constants import shutdown_recovery_content

    await admin_harness.make_user(9531)
    await admin_harness.login()
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_SHUTDOWN_LABEL)
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Maintenance")
    await admin_harness.send_text(ADMIN_TELEGRAM_ID, "Ya, Kirim Pengumuman")
    admin_harness.clear()

    reports = await admin_harness.services.broadcast_service.recover_pending_startups(
        admin_harness.notifier_bot
    )
    assert len(reports) == 1
    assert admin_harness.notifier_recipients() == [9531]
    assert admin_harness.notifier_texts() == [shutdown_recovery_content()]

    admin_harness.clear()
    assert (
        await admin_harness.services.broadcast_service.recover_pending_startups(
            admin_harness.notifier_bot
        )
        == []
    )
    assert admin_harness.notifier_session.sent_messages == []
