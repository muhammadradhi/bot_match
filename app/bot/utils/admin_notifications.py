"""Admin Bot notifications triggered by Public Bot events."""

from __future__ import annotations

from datetime import UTC, datetime
from html import escape

from aiogram import Bot
from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from app.core.constants import (
    ADMIN_MENU_FEEDBACK_LABEL,
    ADMIN_MENU_VERIFICATION_LABEL,
    ADMIN_VERIFICATION_NOTIFY_REVIEW_PREFIX,
    FEEDBACK_CATEGORY_NOTIFICATION_LABELS,
)
from app.core.logging import get_logger
from app.modules.feedback.schemas import FeedbackView

logger = get_logger(__name__)


def _format_datetime(value: datetime | None) -> str:
    if value is None:
        return "-"
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def new_verification_admin_keyboard(verification_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=f"{ADMIN_VERIFICATION_NOTIFY_REVIEW_PREFIX}{verification_id}")],
            [KeyboardButton(text=ADMIN_MENU_VERIFICATION_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Tinjau pengajuan verifikasi",
    )


async def notify_admins_new_verification(
    bot: Bot | None,
    admin_telegram_ids: list[int],
    *,
    verification_id: int | None,
    telegram_id: int,
    submitted_at: datetime | None,
) -> int:
    """Notify configured admins about a newly committed Campus Outfit submission."""
    if bot is None or verification_id is None or not admin_telegram_ids:
        return 0

    text = (
        "<b>Pengajuan Verifikasi Campus Outfit Baru</b>\n\n"
        f"ID pengajuan: <b>#{verification_id}</b>\n"
        f"Telegram ID pengguna: <code>{telegram_id}</code>\n"
        f"Waktu pengajuan: {_format_datetime(submitted_at)}\n\n"
        "Buka antrean Admin Bot untuk memeriksa bukti dan mengambil keputusan."
    )
    keyboard = new_verification_admin_keyboard(verification_id)
    delivered = 0
    for admin_telegram_id in admin_telegram_ids:
        try:
            await bot.send_message(
                chat_id=admin_telegram_id,
                text=text,
                reply_markup=keyboard,
            )
            delivered += 1
        except Exception as exc:  # noqa: BLE001 - delivery must not affect submission
            logger.warning(
                "admin_verification_notification_failed",
                extra={
                    "admin_telegram_id": admin_telegram_id,
                    "verification_id": verification_id,
                    "error_type": type(exc).__name__,
                },
            )
    if delivered:
        logger.info(
            "admin_verification_notification_sent",
            extra={
                "verification_id": verification_id,
                "delivered": delivered,
                "admin_count": len(admin_telegram_ids),
            },
        )
    return delivered


def new_feedback_admin_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=ADMIN_MENU_FEEDBACK_LABEL)]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Buka menu User Feedback",
    )


def format_feedback_admin_notification(feedback: FeedbackView) -> str:
    category_label = FEEDBACK_CATEGORY_NOTIFICATION_LABELS.get(
        feedback.category, feedback.category
    )
    username_line = (
        f"@{escape(feedback.user_telegram_username, quote=False)}"
        if feedback.user_telegram_username
        else "-"
    )
    name_line = (
        escape(feedback.user_display_name, quote=False)
        if feedback.user_display_name
        else "-"
    )
    safe_message = escape(feedback.message, quote=False)
    return (
        "<b>NEW USER FEEDBACK</b>\n\n"
        f"Report ID: <b>#{feedback.feedback_id}</b>\n"
        f"Category: {escape(category_label, quote=False)}\n\n"
        f"From: {username_line}\n"
        f"Telegram ID: <code>{feedback.user_telegram_id}</code>\n"
        f"Name: {name_line}\n"
        f"Time: {_format_datetime(feedback.created_at)}\n\n"
        "Message:\n"
        f"{safe_message}"
    )


async def notify_admins_new_feedback(
    bot: Bot | None,
    admin_telegram_ids: list[int],
    *,
    feedback: FeedbackView,
) -> tuple[int, str | None]:
    """Notify configured admins about new user feedback via the Admin Bot only.

    Returns ``(delivered_count, last_error_type)``. Never raises and never logs
    user message contents or bot credentials.
    """
    if not admin_telegram_ids:
        logger.warning(
            "admin_feedback_notification_skipped_no_admins",
            extra={"feedback_id": feedback.feedback_id},
        )
        return 0, "NoAdminConfigured"
    if bot is None:
        logger.warning(
            "admin_feedback_notification_skipped_no_bot",
            extra={"feedback_id": feedback.feedback_id},
        )
        return 0, "AdminBotNotConfigured"

    text = format_feedback_admin_notification(feedback)
    keyboard = new_feedback_admin_keyboard()
    delivered = 0
    last_error_type: str | None = None
    for admin_telegram_id in admin_telegram_ids:
        try:
            await bot.send_message(
                chat_id=admin_telegram_id,
                text=text,
                reply_markup=keyboard,
            )
            delivered += 1
        except Exception as exc:  # noqa: BLE001 - delivery must not drop saved feedback
            last_error_type = type(exc).__name__
            logger.warning(
                "admin_feedback_notification_failed",
                extra={
                    "admin_telegram_id": admin_telegram_id,
                    "feedback_id": feedback.feedback_id,
                    "error_type": last_error_type,
                },
            )
    if delivered:
        logger.info(
            "admin_feedback_notification_sent",
            extra={
                "feedback_id": feedback.feedback_id,
                "delivered": delivered,
                "admin_count": len(admin_telegram_ids),
            },
        )
    return delivered, last_error_type
