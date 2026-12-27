"""Admin Bot notifications triggered by Public Bot events."""

from __future__ import annotations

from datetime import UTC, datetime

from aiogram import Bot
from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from app.core.constants import (
    ADMIN_MENU_VERIFICATION_LABEL,
    ADMIN_VERIFICATION_NOTIFY_REVIEW_PREFIX,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


def _format_datetime(value: datetime | None) -> str:
    if value is None:
        return "-"
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def new_verification_admin_keyboard(verification_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text=f"{ADMIN_VERIFICATION_NOTIFY_REVIEW_PREFIX}{verification_id}"
                )
            ],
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
