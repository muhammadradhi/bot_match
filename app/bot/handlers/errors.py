"""Global error handler that hides internals from users."""

from __future__ import annotations

from aiogram.types import CallbackQuery, ErrorEvent, Message

from app.core.logging import get_logger

logger = get_logger(__name__)


async def handle_errors(event: ErrorEvent) -> bool:
    logger.error(
        "unhandled_error",
        exc_info=event.exception,
        extra={
            "update_id": event.update.update_id,
            "exception_type": type(event.exception).__name__,
        },
    )
    update_event = event.update.event
    try:
        if isinstance(update_event, CallbackQuery):
            await update_event.answer("Terjadi kesalahan. Silakan coba lagi.", show_alert=True)
        elif isinstance(update_event, Message):
            await update_event.answer("Terjadi kesalahan. Silakan coba lagi.")
    except Exception:  # noqa: BLE001 - error handler must never crash the loop
        logger.exception("error_notification_failed")
    return True
