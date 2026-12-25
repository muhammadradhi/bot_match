"""Phase 5: Automated tests for UX, matching logic & reliability improvements."""

from __future__ import annotations

import pytest
from aiogram.exceptions import TelegramAPIError
from aiogram.types import ReplyKeyboardMarkup

from app.core.constants import MatchStatus


@pytest.mark.unit
class TestUnmatchBlockLogic:
    """Tests for Phase 3: Unmatch vs Block business logic (unit-level)."""

    @pytest.mark.asyncio
    async def test_approval_notification_format(self) -> None:
        """Test the approval notification text format."""
        from app.admin_bot.handlers.verification import _approval_notification

        notification = _approval_notification()
        assert "disetujui" in notification
        assert "TelMatch" in notification

    @pytest.mark.asyncio
    async def test_like_status_flags(self) -> None:
        """Test MatchStatus flag values."""
        assert MatchStatus.ACTIVE.value == "active"
        assert MatchStatus.UNMATCHED.value == "unmatched"

    @pytest.mark.asyncio
    async def test_block_exception_exists(self) -> None:
        """Test that UserBlocked exception exists."""
        from app.core.exceptions import UserBlocked
        assert UserBlocked.__name__ == "UserBlocked"


@pytest.mark.unit
class TestPhase1UX:
    """Phase 1: Verification approval UX tests (no DB needed)."""

    @pytest.mark.asyncio
    async def test_approval_notification_contains_clear_message(self) -> None:
        """Test that approval notification has clear message."""
        from app.admin_bot.handlers.verification import _approval_notification

        notification = _approval_notification()
        lines = notification.strip().split("\n")
        assert len(lines) >= 1
        assert "disetujui" in lines[0].lower()

    @pytest.mark.asyncio
    async def test_approval_notification_mentions_telmatch(self) -> None:
        """Test that approval notification mentions TelMatch."""
        from app.admin_bot.handlers.verification import _approval_notification

        notification = _approval_notification()
        assert "TelMatch" in notification

    @pytest.mark.asyncio
    async def test_navigation_keyboard_is_numeric_reply_keyboard(self) -> None:
        """The main menu uses numbered reply buttons that send real messages."""
        from app.bot.keyboards.common import main_menu_keyboard

        keyboard = main_menu_keyboard()
        assert isinstance(keyboard, ReplyKeyboardMarkup)
        labels = [button.text for row in keyboard.keyboard for button in row]
        assert labels == ["1", "2", "3", "4", "5", "6", "7"]


@pytest.mark.unit
class TestPhase2Navigation:
    """Phase 2: Navigation message tests."""

    @pytest.mark.asyncio
    async def test_candidate_keyboard_has_menu_utama(self) -> None:
        """Test that candidate keyboard includes Menu Utama button."""
        from app.bot.keyboards.discovery import candidate_keyboard

        keyboard = candidate_keyboard(user_id=12345)
        keyboard_rows = keyboard.inline_keyboard
        # Bottom row has Filter Pencarian and Menu Utama
        bottom_row = keyboard_rows[-1]
        assert "Menu Utama" in bottom_row[1].text

    @pytest.mark.asyncio
    async def test_filters_keyboard_has_menu_utama(self) -> None:
        """Test that filters keyboard includes numeric reply buttons and Menu Utama."""
        from app.bot.keyboards.discovery import filters_menu_keyboard

        keyboard = filters_menu_keyboard()
        assert isinstance(keyboard, ReplyKeyboardMarkup)
        labels = [button.text for row in keyboard.keyboard for button in row]
        assert {"1", "2", "3", "4", "Reset Filter", "Mulai Cari", "Menu Utama"} <= set(
            labels
        )
        assert keyboard.keyboard[-1][0].text == "Menu Utama"

    @pytest.mark.asyncio
    async def test_profile_keyboard_uses_compact_numeric_actions(self) -> None:
        """Profile view uses a single compact row of numeric actions."""
        from app.bot.keyboards.common import profile_keyboard

        keyboard = profile_keyboard()
        assert isinstance(keyboard, ReplyKeyboardMarkup)
        assert [
            [button.text for button in row] for row in keyboard.keyboard
        ] == [["1", "2", "3"]]

    @pytest.mark.asyncio
    async def test_settings_keyboard_uses_compact_numeric_actions(self) -> None:
        from app.bot.keyboards.discovery import settings_keyboard

        keyboard = settings_keyboard(discovery_enabled=True)
        assert isinstance(keyboard, ReplyKeyboardMarkup)
        assert [
            [button.text for button in row] for row in keyboard.keyboard
        ] == [["1", "2", "3"]]

    @pytest.mark.asyncio
    async def test_discovery_result_has_no_redundant_navigation_message(self) -> None:
        from app.bot.keyboards.common import match_detail_nav_keyboard

        keyboard = match_detail_nav_keyboard()
        assert isinstance(keyboard, ReplyKeyboardMarkup)
        assert [
            [button.text for button in row] for row in keyboard.keyboard
        ] == [["Kembali ke Daftar", "Menu Utama"]]

    @pytest.mark.asyncio
    async def test_admin_menu_is_compact_reply_keyboard(self) -> None:
        from app.admin_bot.keyboards import admin_reply_keyboard

        keyboard = admin_reply_keyboard()
        assert isinstance(keyboard, ReplyKeyboardMarkup)
        assert [
            [button.text for button in row] for row in keyboard.keyboard
        ] == [
            ["Verifikasi", "Laporan"],
            ["Cari User", "Dashboard"],
            ["Aktivitas", "Logout"],
        ]

    @pytest.mark.asyncio
    async def test_matches_blocks_and_report_keyboards_use_numeric_replies(self) -> None:
        from app.bot.keyboards.discovery import (
            matches_keyboard,
            report_categories_keyboard,
        )
        from app.bot.keyboards.moderation import block_list_keyboard

        matches = matches_keyboard([(12, "Bob"), (13, "Carol")])
        assert isinstance(matches, ReplyKeyboardMarkup)
        match_labels = [button.text for row in matches.keyboard for button in row]
        assert match_labels == ["1", "2", "Cari Profil", "Menu Utama"]

        blocks = block_list_keyboard(
            [(12, "Bob"), (13, "Carol")],
            page=0,
            has_prev=False,
            has_next=True,
        )
        assert isinstance(blocks, ReplyKeyboardMarkup)
        block_labels = [button.text for row in blocks.keyboard for button in row]
        assert block_labels == [
            "1",
            "2",
            "Berikutnya",
            "Kembali",
            "Menu Utama",
        ]

        reports = report_categories_keyboard(12)
        assert isinstance(reports, ReplyKeyboardMarkup)
        report_labels = [button.text for row in reports.keyboard for button in row]
        assert report_labels == [
            "1",
            "2",
            "3",
            "4",
            "5",
            "Batal",
            "Menu Utama",
        ]


@pytest.mark.unit
class TestNetworkErrorReliability:
    """Tests for Phase 4: Telegram network error & reliability."""

    @pytest.mark.asyncio
    async def test_send_main_menu_handles_network_error(self) -> None:
        """Test that send_main_menu handles TelegramAPIError without crashing."""
        from unittest.mock import MagicMock

        # Create a bot mock with send_message that raises TelegramAPIError
        bot = MagicMock()
        bot.send_message = MagicMock(
            side_effect=TelegramAPIError(
                method=None, message="Simulated network error"
            )
        )

        app_mock = MagicMock()
        app_mock.settings.app_name = "TelMatch"
        user_mock = MagicMock()
        user_mock.telegram_id = 12345

        # The function should return False, not raise
        from app.bot.utils.navigation import send_main_menu
        result = await send_main_menu(bot, 12345, app_mock, user_mock)
        assert result is False

    @pytest.mark.asyncio
    async def test_send_main_menu_success_path(self) -> None:
        """Test that send_main_menu returns True on success path."""
        from unittest.mock import MagicMock

        # Create a bot mock with send_message that returns None asynchronously
        async def mock_send_message(*args, **kwargs):
            return None

        bot = MagicMock()
        bot.send_message = mock_send_message

        app_mock = MagicMock()
        app_mock.settings.app_name = "TelMatch"
        user_mock = MagicMock()
        user_mock.telegram_id = 12345

        # The function should return True on success
        from app.bot.utils.navigation import send_main_menu
        result = await send_main_menu(bot, 12345, app_mock, user_mock)
        assert result is True