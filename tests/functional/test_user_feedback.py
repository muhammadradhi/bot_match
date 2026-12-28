"""Functional and integration tests for Menu 8 (Hubungi Admin) & Admin User Feedback."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError
from aiogram.methods import SendMessage
from aiogram.types import ReplyKeyboardMarkup
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select

from app.bot.container import build_services
from app.bot.utils.admin_notifications import (
    format_feedback_admin_notification,
    notify_admins_new_feedback,
)
from app.core.config import Settings
from app.core.constants import (
    ADMIN_FEEDBACK_MARK_RESOLVED_LABEL,
    ADMIN_FEEDBACK_MARK_REVIEWED_LABEL,
    ADMIN_MENU_FEEDBACK_LABEL,
    FEEDBACK_BACK_TO_MENU_LABEL,
    FEEDBACK_CATEGORY_LABELS,
    FEEDBACK_MESSAGE_MAX_LENGTH,
    WIZARD_CANCEL_LABEL,
)
from app.core.database import Database
from app.core.exceptions import AdminRequired, RateLimitExceeded, ValidationError
from app.database.models import AdminAuditLog, Report, UserFeedback
from app.modules.feedback.service import FeedbackService
from tests.conftest import (
    ADMIN_BOT_PASSWORD,
    ADMIN_TELEGRAM_ID,
    BotHarness,
    FakeSession,
    _reply_labels,
)


class _FailingAdminSession(FakeSession):
    async def make_request(self, bot: Bot, method, timeout: int | None = None):
        if isinstance(method, SendMessage):
            raise TelegramNetworkError(method=method, message="network down")
        return await super().make_request(bot, method, timeout=timeout)


@pytest.mark.asyncio
async def test_public_bot_menu_8_appears_and_categories_are_reply_keyboards(
    harness: BotHarness, make_user
) -> None:
    alice = await make_user(8101, name="Alice", username="alice_fb1")
    harness.clear()
    await harness.click(alice.telegram_id, "menu:home")
    assert "8. Hubungi Admin" in harness.messages[-1].text
    assert _reply_labels(harness.messages[-1]) == ["1", "2", "3", "4", "5", "6", "7", "8"]

    harness.clear()
    await harness.send_message(alice.telegram_id, "8")
    last = harness.messages[-1]
    assert "Hubungi Admin TelMatch" in last.text
    assert "Pilih kategori laporan yang sesuai." in last.text
    assert isinstance(last.reply_markup, ReplyKeyboardMarkup)
    assert _reply_labels(last) == [
        FEEDBACK_CATEGORY_LABELS["bug"],
        FEEDBACK_CATEGORY_LABELS["issue"],
        FEEDBACK_CATEGORY_LABELS["suggestion"],
        FEEDBACK_CATEGORY_LABELS["other"],
        FEEDBACK_BACK_TO_MENU_LABEL,
    ]


@pytest.mark.asyncio
async def test_public_bot_feedback_back_to_menu_and_cancel_create_no_record(
    harness: BotHarness, make_user, database: Database
) -> None:
    alice = await make_user(8102, name="Alice", username="alice_fb2")
    harness.clear()
    await harness.click(alice.telegram_id, "menu:home")
    await harness.send_message(alice.telegram_id, "8")
    await harness.send_message(alice.telegram_id, FEEDBACK_BACK_TO_MENU_LABEL)
    assert "Menu Utama TelMatch" in harness.messages[-1].text

    await harness.send_message(alice.telegram_id, "8")
    await harness.send_message(alice.telegram_id, FEEDBACK_CATEGORY_LABELS["bug"])
    assert "Ceritakan secara singkat laporan atau masukan kamu." in harness.messages[-1].text
    await harness.send_message(alice.telegram_id, WIZARD_CANCEL_LABEL)
    assert any("dibatalkan" in (m.text or "").lower() for m in harness.messages)
    assert "Menu Utama TelMatch" in harness.messages[-1].text

    async with database.session_factory() as session:
        rows = (await session.execute(select(UserFeedback))).scalars().all()
        assert rows == []


@pytest.mark.asyncio
async def test_public_bot_feedback_rejects_empty_and_over_limit_and_free_text_category(
    harness: BotHarness, make_user, database: Database
) -> None:
    alice = await make_user(8103, name="Alice", username="alice_fb3")
    await harness.click(alice.telegram_id, "menu:home")
    await harness.send_message(alice.telegram_id, "8")

    # Free-text category is rejected
    harness.clear()
    await harness.send_message(alice.telegram_id, "bug aja")
    assert "gunakan tombol" in harness.messages[-1].text.lower()

    # Valid category
    await harness.send_message(alice.telegram_id, FEEDBACK_CATEGORY_LABELS["issue"])

    # Empty/whitespace rejected
    harness.clear()
    await harness.send_message(alice.telegram_id, "   ")
    assert "tidak boleh kosong" in harness.messages[-1].text.lower()

    # Over 2000 chars rejected
    harness.clear()
    await harness.send_message(alice.telegram_id, "x" * (FEEDBACK_MESSAGE_MAX_LENGTH + 1))
    assert "terlalu panjang" in harness.messages[-1].text.lower()
    assert str(FEEDBACK_MESSAGE_MAX_LENGTH) in harness.messages[-1].text

    async with database.session_factory() as session:
        rows = (await session.execute(select(UserFeedback))).scalars().all()
        assert rows == []


@pytest.mark.asyncio
async def test_public_bot_feedback_submit_persists_notifies_admin_and_clears_fsm(
    harness: BotHarness, make_user, database: Database
) -> None:
    alice = await make_user(8104, name="Alice Tester", username="alice_fb4")

    admin_notify_session = FakeSession()
    admin_notify_bot = Bot(
        token="123456:ADMIN-TEST",
        session=admin_notify_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    previous = harness.dispatcher.get("admin_notifier_bot")
    harness.dispatcher["admin_notifier_bot"] = admin_notify_bot
    try:
        await harness.click(alice.telegram_id, "menu:home")
        await harness.send_message(alice.telegram_id, "8")
        await harness.send_message(alice.telegram_id, FEEDBACK_CATEGORY_LABELS["bug"])
        await harness.send_message(alice.telegram_id, "Tombol discovery kadang macet.")
    finally:
        harness.dispatcher["admin_notifier_bot"] = previous

    texts = [m.text or "" for m in harness.messages]
    assert any("Laporan kamu berhasil dikirim!" in t for t in texts)
    assert "Menu Utama TelMatch" in texts[-1]

    # DB persisted with notification_delivered=True
    async with database.session_factory() as session:
        fb = (await session.execute(select(UserFeedback))).scalar_one()
        assert fb.user_id == alice.id
        assert fb.category == "bug"
        assert fb.message == "Tombol discovery kadang macet."
        assert fb.status == "pending"
        assert fb.notification_delivered is True
        assert fb.notification_error is None

    # Sent ONLY via admin_notifier_bot to ADMIN_TELEGRAM_ID allowlist
    assert len(admin_notify_session.messages) == 1
    admin_msg = admin_notify_session.messages[0]
    assert admin_msg.chat_id == ADMIN_TELEGRAM_ID
    assert "NEW USER FEEDBACK" in admin_msg.text
    assert f"Report ID: <b>#{fb.id}</b>" in admin_msg.text
    assert "Category: Bug Report" in admin_msg.text
    assert "From: @alice_fb4" in admin_msg.text
    assert f"Telegram ID: <code>{alice.telegram_id}</code>" in admin_msg.text
    assert "Name: Alice Tester" in admin_msg.text
    assert "Tombol discovery kadang macet." in admin_msg.text

    # FSM returned to main menu state cleanly (can immediately navigate Menu 1/7)
    harness.clear()
    await harness.send_message(alice.telegram_id, "7")
    assert "Pengaturan" in harness.messages[-1].text


@pytest.mark.asyncio
async def test_notification_failure_does_not_drop_saved_feedback(
    harness: BotHarness, admin_dispatcher: Dispatcher, make_user, database: Database
) -> None:
    alice = await make_user(8105, name="Alice Fail", username="alice_fb5")

    failing_admin_session = _FailingAdminSession()
    failing_admin_bot = Bot(
        token="123456:ADMIN-TEST",
        session=failing_admin_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    previous = harness.dispatcher.get("admin_notifier_bot")
    harness.dispatcher["admin_notifier_bot"] = failing_admin_bot
    try:
        await harness.click(alice.telegram_id, "menu:home")
        await harness.send_message(alice.telegram_id, "8")
        await harness.send_message(alice.telegram_id, FEEDBACK_CATEGORY_LABELS["suggestion"])
        await harness.send_message(alice.telegram_id, "Tolong tambah fitur dark mode.")
    finally:
        harness.dispatcher["admin_notifier_bot"] = previous

    # Feedback is STILL saved with failure marker so admins can spot it
    async with database.session_factory() as session:
        fb = (await session.execute(select(UserFeedback))).scalar_one()
        assert fb.message == "Tolong tambah fitur dark mode."
        assert fb.status == "pending"
        assert fb.notification_delivered is False
        assert fb.notification_error == "TelegramNetworkError"

    # Admin Bot sees warning about undelivered notification
    admin_session = FakeSession()
    admin_bot = Bot(
        token="123456:ADMIN-BOT",
        session=admin_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    admin_harness = BotHarness(admin_bot, admin_dispatcher, admin_session, admin_dispatcher["app"])
    await admin_harness.send_message(ADMIN_TELEGRAM_ID, "/login")
    await admin_harness.send_message(ADMIN_TELEGRAM_ID, ADMIN_BOT_PASSWORD)
    admin_harness.clear()
    await admin_harness.send_message(ADMIN_TELEGRAM_ID, ADMIN_MENU_FEEDBACK_LABEL)
    assert "Notifikasi gagal terkirim: <b>1</b>" in admin_harness.messages[-1].text
    assert "Notif gagal" in admin_harness.messages[-1].text


@pytest.mark.asyncio
async def test_feedback_rate_limit_and_admin_authorization(
    settings: Settings, make_user, database: Database
) -> None:
    limited_settings = settings.model_copy(update={"feedback_max_per_hour": 2})
    service = FeedbackService(database.session_factory, limited_settings)
    alice = await make_user(8106, name="Alice Rate", username="alice_fb6")

    await service.submit_feedback(alice.id, "bug", "Laporan 1")
    await service.submit_feedback(alice.id, "issue", "Laporan 2")
    with pytest.raises(RateLimitExceeded):
        await service.submit_feedback(alice.id, "other", "Laporan 3")

    with pytest.raises(ValidationError):
        await service.submit_feedback(alice.id, "bug", "   ")
    with pytest.raises(ValidationError):
        await service.submit_feedback(alice.id, "bug", "a" * (FEEDBACK_MESSAGE_MAX_LENGTH + 1))

    # Non-admin blocked in service layer
    with pytest.raises(AdminRequired):
        await service.list_feedback(123456789)
    with pytest.raises(AdminRequired):
        await service.count_feedback(123456789)
    with pytest.raises(AdminRequired):
        await service.update_feedback_status(123456789, 1, "reviewed")


@pytest.mark.asyncio
async def test_admin_bot_feedback_list_detail_status_update_and_non_admin_denied(
    admin_dispatcher: Dispatcher, make_user, database: Database, settings: Settings
) -> None:
    alice = await make_user(8107, name="Alice AdminView", username="alice_fb7")
    saved = await FeedbackService(database.session_factory, settings).submit_feedback(
        alice.id, "other", "Bagaimana cara ganti fakultas?"
    )

    services = build_services(settings, database=database)
    admin_auth = admin_dispatcher["admin_auth"]
    admin_auth.reset_state()
    previous_app = admin_dispatcher["app"]
    admin_dispatcher["app"] = services
    admin_session = FakeSession()
    admin_bot = Bot(
        token="123456:ADMIN-BOT",
        session=admin_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    admin_harness = BotHarness(admin_bot, admin_dispatcher, admin_session, services)
    try:
        # Non-admin denied by middleware
        await admin_harness.send_message(555555555, ADMIN_MENU_FEEDBACK_LABEL)
        assert not any("User Feedback:" in (m.text or "") for m in admin_harness.messages)

        # Admin logs in and opens User Feedback
        await admin_harness.send_message(ADMIN_TELEGRAM_ID, "/login")
        await admin_harness.send_message(ADMIN_TELEGRAM_ID, ADMIN_BOT_PASSWORD)
        admin_harness.clear()
        await admin_harness.send_message(ADMIN_TELEGRAM_ID, ADMIN_MENU_FEEDBACK_LABEL)
        assert "User Feedback: Pending" in admin_harness.messages[-1].text
        assert f"#{saved.feedback_id}" in admin_harness.messages[-1].text

        # Open detail #1
        admin_harness.clear()
        await admin_harness.send_message(ADMIN_TELEGRAM_ID, "1")
        detail_msg = admin_harness.messages[-1]
        assert f"User Feedback #{saved.feedback_id}" in detail_msg.text
        assert "Bagaimana cara ganti fakultas?" in detail_msg.text
        assert "@alice_fb7" in detail_msg.text
        assert str(alice.telegram_id) in detail_msg.text
        assert ADMIN_FEEDBACK_MARK_REVIEWED_LABEL in _reply_labels(detail_msg)
        assert ADMIN_FEEDBACK_MARK_RESOLVED_LABEL in _reply_labels(detail_msg)

        # Mark Reviewed
        admin_harness.clear()
        await admin_harness.send_message(ADMIN_TELEGRAM_ID, ADMIN_FEEDBACK_MARK_REVIEWED_LABEL)
        assert "Status: <b>Reviewed</b>" in admin_harness.messages[-1].text
        assert ADMIN_FEEDBACK_MARK_RESOLVED_LABEL in _reply_labels(admin_harness.messages[-1])

        # Mark Resolved
        admin_harness.clear()
        await admin_harness.send_message(ADMIN_TELEGRAM_ID, ADMIN_FEEDBACK_MARK_RESOLVED_LABEL)
        assert "Status: <b>Resolved</b>" in admin_harness.messages[-1].text
    finally:
        admin_dispatcher["app"] = previous_app

    # Verify DB & audit logs
    async with database.session_factory() as session:
        fb = await session.get(UserFeedback, saved.feedback_id)
        assert fb is not None
        assert fb.status == "resolved"
        assert fb.reviewed_by_admin_telegram_id == ADMIN_TELEGRAM_ID
        assert fb.reviewed_at is not None
        assert fb.resolved_at is not None
        logs = (
            await session.execute(
                select(AdminAuditLog)
                .where(AdminAuditLog.target_type == "user_feedback")
                .order_by(AdminAuditLog.id.asc())
            )
        ).scalars().all()
        assert [log.action for log in logs] == ["feedback.reviewed", "feedback.resolved"]


@pytest.mark.asyncio
async def test_user_feedback_is_separate_from_report_user(
    settings: Settings, make_user, database: Database
) -> None:
    alice = await make_user(8108, name="Alice Sep", username="alice_fb8")
    bob = await make_user(8109, name="Bob Sep", username="bob_fb8")
    services = build_services(settings, database=database)

    await services.feedback_service.submit_feedback(alice.id, "bug", "Bug pada tampilan filter.")
    report_id = await services.moderation_service.report_user(
        alice.id, bob.id, "spam", "Mengirim spam."
    )

    async with database.session_factory() as session:
        feedbacks = (await session.execute(select(UserFeedback))).scalars().all()
        reports = (await session.execute(select(Report))).scalars().all()
        assert len(feedbacks) == 1
        assert len(reports) == 1
        assert reports[0].id == report_id
        assert reports[0].category == "spam"
        assert feedbacks[0].category == "bug"


@pytest.mark.asyncio
async def test_public_bot_feedback_reproduction_saran_masukan_short_text(
    harness: BotHarness, make_user, database: Database
) -> None:
    """Regression for manual report: category 3 + short text 'min' must be saved."""
    alice = await make_user(8111, name="Alice Repro", username="alice_fb11")

    admin_notify_session = FakeSession()
    admin_notify_bot = Bot(
        token="123456:ADMIN-TEST",
        session=admin_notify_session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    previous = harness.dispatcher.get("admin_notifier_bot")
    harness.dispatcher["admin_notifier_bot"] = admin_notify_bot
    try:
        await harness.click(alice.telegram_id, "menu:home")
        await harness.send_message(alice.telegram_id, "8")
        await harness.send_message(alice.telegram_id, FEEDBACK_CATEGORY_LABELS["suggestion"])
        assert "Ceritakan secara singkat laporan atau masukan kamu." in harness.messages[-1].text

        harness.clear()
        await harness.send_message(alice.telegram_id, "min")
    finally:
        harness.dispatcher["admin_notifier_bot"] = previous

    texts = [m.text or "" for m in harness.messages]
    assert not any("Terjadi kesalahan" in t for t in texts)
    assert any("Laporan kamu berhasil dikirim!" in t for t in texts)
    assert "Menu Utama TelMatch" in texts[-1]

    async with database.session_factory() as session:
        fb = (await session.execute(select(UserFeedback))).scalar_one()
        assert fb.user_id == alice.id
        assert fb.category == "suggestion"
        assert fb.message == "min"
        assert fb.status == "pending"
        assert fb.notification_delivered is True
        assert fb.notification_error is None

    assert len(admin_notify_session.messages) == 1
    assert admin_notify_session.messages[0].chat_id == ADMIN_TELEGRAM_ID
    assert "Suggestion &amp; Feedback" in admin_notify_session.messages[0].text

    # The FSM is cleared, so a follow-up message is handled as normal main-menu input.
    harness.clear()
    await harness.send_message(alice.telegram_id, "halooooooooo")
    follow_up_texts = [m.text or "" for m in harness.messages]
    assert not any("Terjadi kesalahan" in text for text in follow_up_texts)
    assert any("Pilihan tidak dikenal" in text for text in follow_up_texts)


@pytest.mark.asyncio
async def test_user_feedbacks_migration_creates_table_columns_and_indexes(
    database: Database,
) -> None:
    """Regression: the Hubungi Admin table must exist after migrating to head."""
    async with database.engine.connect() as conn:

        def _inspect(sync_conn) -> tuple[bool, set[str], set[str]]:
            inspector = sa_inspect(sync_conn)
            exists = inspector.has_table("user_feedbacks")
            if not exists:
                return False, set(), set()
            columns = {column["name"] for column in inspector.get_columns("user_feedbacks")}
            indexes = {index["name"] for index in inspector.get_indexes("user_feedbacks")}
            return True, columns, indexes

        exists, columns, indexes = await conn.run_sync(_inspect)

    assert exists
    assert {
        "id",
        "user_id",
        "category",
        "message",
        "status",
        "notification_delivered",
        "notification_error",
        "reviewed_by_admin_telegram_id",
        "reviewed_at",
        "resolved_at",
        "created_at",
        "updated_at",
    } <= columns
    assert {
        "ix_user_feedbacks_user_id_created_at",
        "ix_user_feedbacks_status_created_at",
        "ix_user_feedbacks_notification_delivered",
    } <= indexes


@pytest.mark.asyncio
async def test_notify_admins_helper_escapes_html_and_handles_missing_bot(
    make_user, database: Database, settings: Settings
) -> None:
    alice = await make_user(8110, name="Alice <XSS>", username="alice_fb10")
    service = FeedbackService(database.session_factory, settings)
    fb = await service.submit_feedback(alice.id, "bug", "Error <script>alert(1)</script>")

    formatted = format_feedback_admin_notification(fb)
    assert "&lt;XSS&gt;" in formatted
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in formatted
    assert "<script>" not in formatted

    delivered, err = await notify_admins_new_feedback(None, [ADMIN_TELEGRAM_ID], feedback=fb)
    assert delivered == 0
    assert err == "AdminBotNotConfigured"
    assert isinstance(fb.created_at, datetime)
    assert fb.created_at.tzinfo is not None or fb.created_at.tzinfo == UTC
