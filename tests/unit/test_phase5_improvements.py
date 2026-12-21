"""Phase 5: Automated tests for UX, matching logic & reliability improvements."""

from __future__ import annotations

import pytest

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
    async def test_navigation_keyboard_includes_menu_utama(self) -> None:
        """Test that main menu keyboard includes Menu Utama button."""
        from app.bot.keyboards.common import main_menu_keyboard

        keyboard = main_menu_keyboard()
        keyboard_rows = keyboard.inline_keyboard
        # Menu Utama is in its own row at the bottom
        assert any("Menu Utama" in button.text for row in keyboard_rows for button in row)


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
        """Test that filters keyboard includes Menu Utama button."""
        from app.bot.keyboards.discovery import filters_menu_keyboard

        keyboard = filters_menu_keyboard()
        keyboard_rows = keyboard.inline_keyboard
        # Bottom row has Menu Utama as second button
        bottom_row = keyboard_rows[-1]
        assert "Menu Utama" in bottom_row[1].text

    @pytest.mark.asyncio
    async def test_profile_keyboard_has_menu_utama(self) -> None:
        """Test that profile keyboard includes Menu Utama button."""
        from app.bot.keyboards.discovery import profile_keyboard

        keyboard = profile_keyboard()
        keyboard_rows = keyboard.inline_keyboard
        # Menu Utama is in row 1, column 0
        assert "Menu Utama" in keyboard_rows[1][0].text


@pytest.mark.unit
class TestNetworkErrorReliability:
    """Tests for Phase 4: Telegram network error & reliability."""

    @pytest.mark.asyncio
    async def test_send_main_menu_handles_network_error(self) -> None:
        """Test that send_main_menu handles TelegramAPIError without crashing."""
        from unittest.mock import MagicMock, patch

        # Mock Bot.__init__ to avoid token validation
        original_init = object.__setattr__(object, '__init__', lambda s, *a, **kw: None)  # dummy
        
        from aiogram import Bot
        from aiogram.exceptions import TelegramAPIError
        
        with patch.object(Bot, '__init__', lambda self, token, **kwargs: None):
            # Create bot instance - token validation will be skipped
            bot = Bot(token="dummy")
            
            # Mock send_message to raise TelegramAPIError
            original_send = bot.send_message
            async def raise_telegram_error(*args, **kwargs):
                raise TelegramAPIError(method=None, message="Simulated network error")
            bot.send_message = raise_telegram_error
            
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
        from unittest.mock import MagicMock, patch

        with patch.object(object, '__init__', lambda s, *a, **kw: None):
            from aiogram import Bot
            
            bot = object.__new__(object)
            bot.send_message = MagicMock(return_value=None)
            
            app_mock = MagicMock()
            app_mock.settings.app_name = "TelMatch"
            user_mock = MagicMock()
            user_mock.telegram_id = 12345

            from app.bot.utils.navigation import send_main_menu
            result = await send_main_menu(bot, 12345, app_mock, user_mock)
            assert result is True