"""Functional tests for General Announcements via the Admin Bot and Public Bot."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
import pytest_asyncio
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.methods import SendMessage
from aiogram.types import Chat, Message, PhotoSize, Update
from aiogram.types import User as TgUser

from app.bot.container import build_services
from app.core.constants import (
    ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL,
    ADMIN_ANNOUNCEMENT_BACK_PENGUMUMAN_LABEL,
    ADMIN_ANNOUNCEMENT_CANCEL_LABEL,
    ADMIN_ANNOUNCEMENT_CREATE_LABEL,
    ADMIN_ANNOUNCEMENT_EDIT_LABEL,
    ADMIN_ANNOUNCEMENT_HISTORY_LABEL,
    ADMIN_ANNOUNCEMENT_SEND_LABEL,
    ADMIN_MENU_ANNOUNCEMENT_LABEL,
    ADMIN_NEXT_LABEL,
    ADMIN_PREV_LABEL,
    LOGIN_ADMIN_LABEL,
)
from tests.conftest import ADMIN_BOT_PASSWORD, ADMIN_TELEGRAM_ID, _reply_labels
from tests.functional.test_admin_bot import AdminFakeSession

pytestmark = pytest.mark.asyncio


class AdminAnnouncementHarness:
    def __init__(
        self,
        admin_bot: Bot,
        dispatcher: Dispatcher,
        admin_session: AdminFakeSession,
        notifier_session: AdminFakeSession,
    ) -> None:
        self.admin_bot = admin_bot
        self.dispatcher = dispatcher
        self.admin_session = admin_session
        self.notifier_session = notifier_session
        self._update_id = 1

    async def send_text(self, user_id: int, text: str) -> None:
        update_id = self._update_id
        self._update_id += 1
        message = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=user_id, type="private"),
            from_user=TgUser(id=user_id, is_bot=False, first_name="Admin"),
            text=text,
        )
        await self.dispatcher.feed_update(
            self.admin_bot, Update(update_id=update_id, message=message)
        )

    async def send_photo(self, user_id: int) -> None:
        update_id = self._update_id
        self._update_id += 1
        message = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=user_id, type="private"),
            from_user=TgUser(id=user_id, is_bot=False, first_name="Admin"),
            photo=[PhotoSize(file_id="p1", file_unique_id="u1", width=100, height=100)],
        )
        await self.dispatcher.feed_update(
            self.admin_bot, Update(update_id=update_id, message=message)
        )

    async def login(self) -> None:
        await self.send_text(ADMIN_TELEGRAM_ID, LOGIN_ADMIN_LABEL)
        await self.send_text(ADMIN_TELEGRAM_ID, ADMIN_BOT_PASSWORD)
        self.admin_session.requests.clear()
        self.notifier_session.requests.clear()

    @property
    def last_admin_message(self) -> SendMessage:
        return self.admin_session.sent_messages[-1]


@pytest_asyncio.fixture
async def ann_harness(
    admin_dispatcher: Dispatcher,
    database,
    settings,
    storage,
) -> AdminAnnouncementHarness:
    services = build_services(settings, database=database, storage=storage)
    admin_session = AdminFakeSession()
    notifier_session = AdminFakeSession()
    admin_bot = Bot(
        token="123456:ADMIN-ANN-TEST",
        session=admin_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    notifier_bot = Bot(
        token="123456:PUBLIC-ANN-TEST",
        session=notifier_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    admin_dispatcher["app"] = services
    admin_dispatcher["notifier_bot"] = notifier_bot
    admin_dispatcher["admin_auth"].reset_state()
    storage = getattr(admin_dispatcher.storage, "storage", None)
    if isinstance(storage, dict):
        storage.clear()
    await admin_dispatcher["admin_auth"].logout(ADMIN_TELEGRAM_ID)
    return AdminAnnouncementHarness(admin_bot, admin_dispatcher, admin_session, notifier_session)


async def test_announcement_preview_edit_cancel_and_send_via_public_bot(
    ann_harness: AdminAnnouncementHarness,
    auth_service,
) -> None:
    await auth_service.get_or_create_user(5001)
    await auth_service.get_or_create_user(5002)

    await ann_harness.login()
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_ANNOUNCEMENT_LABEL)
    assert "Total target saat ini: 2 pengguna" in ann_harness.last_admin_message.text
    assert _reply_labels(ann_harness.last_admin_message) == [
        ADMIN_ANNOUNCEMENT_CREATE_LABEL,
        ADMIN_ANNOUNCEMENT_HISTORY_LABEL,
        ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL,
    ]

    # Non-text rejected while composing.
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_ANNOUNCEMENT_CREATE_LABEL)
    await ann_harness.send_photo(ADMIN_TELEGRAM_ID)
    assert "harus berupa teks biasa" in ann_harness.last_admin_message.text

    # Compose -> preview -> edit -> cancel -> nothing sent to Public Bot.
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, "Draf awal")
    assert "Draf awal" in ann_harness.last_admin_message.text
    assert ann_harness.last_admin_message.parse_mode is None

    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_ANNOUNCEMENT_EDIT_LABEL)
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, "Teks batal")
    assert "Teks batal" in ann_harness.last_admin_message.text
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_ANNOUNCEMENT_CANCEL_LABEL)
    assert "dibatalkan" in ann_harness.last_admin_message.text.lower()
    assert ann_harness.notifier_session.sent_messages == []

    # Compose -> non-text in preview handled cleanly -> confirm sends via Public Bot.
    final_text = "Pengumuman resmi\n<b>Literal HTML</b>"
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_ANNOUNCEMENT_CREATE_LABEL)
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, final_text)
    await ann_harness.send_photo(ADMIN_TELEGRAM_ID)
    assert "Pilihan tidak dikenal" in ann_harness.last_admin_message.text

    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_ANNOUNCEMENT_SEND_LABEL)
    report_msg = ann_harness.last_admin_message
    assert "Laporan Pengumuman Umum" in report_msg.text
    assert "Berhasil terkirim: 2" in report_msg.text
    assert "Gagal terkirim: 0" in report_msg.text
    assert final_text in report_msg.text
    assert report_msg.parse_mode is None

    public_sends = ann_harness.notifier_session.sent_messages
    assert [int(msg.chat_id) for msg in public_sends] == [5001, 5002]
    assert all(msg.text == final_text for msg in public_sends)
    assert all(msg.parse_mode is None for msg in public_sends)


async def test_announcement_history_pagination_preserves_keyboard_on_invalid_input(
    ann_harness: AdminAnnouncementHarness,
    auth_service,
) -> None:
    await auth_service.get_or_create_user(6001)
    service = ann_harness.dispatcher["app"].general_announcement_service
    for idx in range(6):
        await service.create_announcement(
            ADMIN_TELEGRAM_ID,
            f"Pengumuman ke-{idx + 1}",
            request_token=f"hist-tok-{idx + 1}",
        )

    await ann_harness.login()
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_MENU_ANNOUNCEMENT_LABEL)
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_ANNOUNCEMENT_HISTORY_LABEL)
    assert "Halaman 1 • Total: 6" in ann_harness.last_admin_message.text
    labels_page_1 = _reply_labels(ann_harness.last_admin_message)
    assert ADMIN_NEXT_LABEL in labels_page_1
    assert ADMIN_PREV_LABEL not in labels_page_1

    # Invalid number must preserve current page keyboard.
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, "99")
    assert "Pilihan tidak dikenal" in ann_harness.last_admin_message.text
    assert _reply_labels(ann_harness.last_admin_message) == labels_page_1

    # Invalid non-text must also preserve current page keyboard.
    await ann_harness.send_photo(ADMIN_TELEGRAM_ID)
    assert "Pilihan tidak dikenal" in ann_harness.last_admin_message.text
    assert _reply_labels(ann_harness.last_admin_message) == labels_page_1

    # Open item 1 detail and navigate back.
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, "1")
    assert "Detail Pengumuman Umum" in ann_harness.last_admin_message.text
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_ANNOUNCEMENT_BACK_PENGUMUMAN_LABEL)
    assert "Pengumuman Umum TelMatch" in ann_harness.last_admin_message.text

    # Go to page 2 and back to page 1.
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_ANNOUNCEMENT_HISTORY_LABEL)
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_NEXT_LABEL)
    assert "Halaman 2 • Total: 6" in ann_harness.last_admin_message.text
    assert ADMIN_PREV_LABEL in _reply_labels(ann_harness.last_admin_message)
    await ann_harness.send_text(ADMIN_TELEGRAM_ID, ADMIN_PREV_LABEL)
    assert "Halaman 1 • Total: 6" in ann_harness.last_admin_message.text
