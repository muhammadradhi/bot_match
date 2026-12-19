"""TelMatch bot entry point."""

from __future__ import annotations

import asyncio

from app.bot import create_bot
from app.bot.container import build_services
from app.bot.dispatcher import create_dispatcher
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger


async def run() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)

    services = build_services(settings)
    bot = create_bot(settings.bot_token.get_secret_value())
    dispatcher = create_dispatcher(services)

    logger.info(
        "bot_starting",
        extra={
            "app_env": settings.app_env,
            "admin_count": len(settings.admin_telegram_ids),
            "campus_outfit_pending_ttl_hours": settings.campus_outfit_pending_ttl_hours,
        },
    )
    try:
        try:
            await services.verification_service.expire_stale_pending()
        except Exception:  # noqa: BLE001 - expiry failure must not stop the bot
            logger.exception("campus_outfit_expiry_failed")
        try:
            await services.verification_service.cleanup_evidence()
        except Exception:  # noqa: BLE001 - cleanup failure must not stop the bot
            logger.exception("campus_outfit_evidence_cleanup_failed")
        await dispatcher.start_polling(
            bot,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    finally:
        await services.database.dispose()
        await bot.session.close()
        logger.info("bot_stopped")


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
