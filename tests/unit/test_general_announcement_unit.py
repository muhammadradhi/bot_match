"""Unit tests for general announcement validation, keyboards, and bot separation."""

from __future__ import annotations

import pytest
from aiogram.types import ReplyKeyboardMarkup

from app.admin_bot.handlers.announcements import (
    _detail_text,
    _history_text,
    _preview_text,
    _report_text,
)
from app.admin_bot.keyboards import (
    admin_reply_keyboard,
    announcement_detail_keyboard,
    announcement_history_keyboard,
    announcement_input_keyboard,
    announcement_menu_keyboard,
    announcement_preview_keyboard,
)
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
    GENERAL_ANNOUNCEMENT_MAX_LENGTH,
    WIZARD_CANCEL_LABEL,
)
from app.core.exceptions import ValidationError
from app.modules.announcements.schemas import (
    GeneralAnnouncementFailure,
    GeneralAnnouncementReport,
    GeneralAnnouncementView,
)
from app.modules.announcements.service import (
    telegram_text_units,
    validate_announcement_content,
)


def _sample_view(
    *,
    content: str = "Halo semua!\n<b>Bukan HTML</b> 😀",
    status: str = "completed",
    failed: int = 0,
) -> GeneralAnnouncementView:
    from datetime import UTC, datetime

    now = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
    return GeneralAnnouncementView(
        announcement_id=7,
        content=content,
        status=status,
        total_targets=3,
        successful=3 - failed,
        failed=failed,
        admin_telegram_id=999999,
        created_at=now,
        started_at=now,
        completed_at=now,
    )


def test_validate_announcement_content_accepts_plain_multiline_and_emoji() -> None:
    text = "Pengumuman Penting!\nBaris kedua 🎉\n<b>Literal tags</b>"
    assert validate_announcement_content(text) == text


def test_validate_announcement_content_rejects_empty_and_whitespace() -> None:
    with pytest.raises(ValidationError):
        validate_announcement_content("")
    with pytest.raises(ValidationError):
        validate_announcement_content("   \n\t  ")


def test_validate_announcement_content_enforces_utf16_limit() -> None:
    # Each emoji above BMP takes 2 UTF-16 code units.
    emoji_count = GENERAL_ANNOUNCEMENT_MAX_LENGTH // 2
    exact_limit = "😀" * emoji_count
    assert telegram_text_units(exact_limit) == GENERAL_ANNOUNCEMENT_MAX_LENGTH
    assert validate_announcement_content(exact_limit) == exact_limit

    over_limit = exact_limit + "a"
    with pytest.raises(ValidationError):
        validate_announcement_content(over_limit)


def test_admin_announcement_keyboards() -> None:
    main_labels = [btn.text for row in admin_reply_keyboard().keyboard for btn in row]
    assert ADMIN_MENU_ANNOUNCEMENT_LABEL in main_labels

    menu_kb = announcement_menu_keyboard()
    assert isinstance(menu_kb, ReplyKeyboardMarkup)
    assert [btn.text for row in menu_kb.keyboard for btn in row] == [
        ADMIN_ANNOUNCEMENT_CREATE_LABEL,
        ADMIN_ANNOUNCEMENT_HISTORY_LABEL,
        ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL,
    ]

    input_kb = announcement_input_keyboard()
    assert [btn.text for row in input_kb.keyboard for btn in row] == [
        WIZARD_CANCEL_LABEL,
        ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL,
    ]

    preview_kb = announcement_preview_keyboard()
    assert [btn.text for row in preview_kb.keyboard for btn in row] == [
        ADMIN_ANNOUNCEMENT_SEND_LABEL,
        ADMIN_ANNOUNCEMENT_EDIT_LABEL,
        ADMIN_ANNOUNCEMENT_CANCEL_LABEL,
        ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL,
    ]

    history_kb = announcement_history_keyboard(3, has_prev=True, has_next=True)
    assert [btn.text for row in history_kb.keyboard for btn in row] == [
        "1",
        "2",
        "3",
        ADMIN_PREV_LABEL,
        ADMIN_NEXT_LABEL,
        ADMIN_ANNOUNCEMENT_BACK_PENGUMUMAN_LABEL,
        ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL,
    ]

    detail_kb = announcement_detail_keyboard()
    assert [btn.text for row in detail_kb.keyboard for btn in row] == [
        ADMIN_ANNOUNCEMENT_BACK_PENGUMUMAN_LABEL,
        ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL,
    ]


def test_announcement_text_formatters_preserve_literal_content() -> None:
    view = _sample_view(failed=1)
    failures = [GeneralAnnouncementFailure(telegram_id=111, error_reason="TelegramForbiddenError")]
    report = GeneralAnnouncementReport(
        announcement_id=view.announcement_id,
        content=view.content,
        status=view.status,
        total_targets=view.total_targets,
        successful=view.successful,
        failed=view.failed,
        admin_telegram_id=view.admin_telegram_id,
        created_at=view.created_at,
        started_at=view.started_at,
        completed_at=view.completed_at,
        failures=failures,
    )

    preview = _preview_text(view.content, 3)
    assert view.content in preview
    assert "Total target: 3 pengguna terdaftar." in preview

    report_text = _report_text(report)
    assert view.content in report_text
    assert "111: TelegramForbiddenError" in report_text

    detail = _detail_text(view, failures)
    assert view.content in detail
    assert "111: TelegramForbiddenError" in detail

    history = _history_text([view], page=0, total=1)
    assert "#7" in history
    assert "Halaman 1 • Total: 1" in history


def test_public_bot_has_no_announcement_router() -> None:
    import inspect

    from app.bot import dispatcher as public_dispatcher

    source = inspect.getsource(public_dispatcher)
    assert "admin_announcements" not in source
    assert "announcement" not in source.lower()
