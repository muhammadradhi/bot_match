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
    admin_notifier_bot = None
    admin_ids = getattr(settings, "admin_telegram_ids", [])
    admin_bot_token = getattr(settings, "admin_bot_token", None)
    if admin_ids and admin_bot_token is not None:
        token = admin_bot_token.get_secret_value().strip()
        if token:
            admin_notifier_bot = create_bot(token)
        else:
            logger.warning("admin_notifier_disabled_missing_token")
    elif admin_ids:
        logger.warning("admin_notifier_disabled_missing_token")
    if admin_notifier_bot is not None:
        dispatcher = create_dispatcher(services, admin_notifier_bot=admin_notifier_bot)
    else:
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
        try:
            await services.broadcast_service.recover_pending_startups(bot)
        except Exception:  # noqa: BLE001 - recovery failure must not stop the bot
            logger.exception("startup_recovery_failed")
        announcement_service = getattr(services, "general_announcement_service", None)
        if announcement_service is not None:
            try:
                await announcement_service.recover_interrupted(bot)
            except Exception:  # noqa: BLE001 - recovery failure must not stop the bot
                logger.exception("general_announcement_recovery_failed")
        await dispatcher.start_polling(
            bot,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    finally:
        await services.database.dispose()
        await bot.session.close()
        if admin_notifier_bot is not None:
            await admin_notifier_bot.session.close()
        logger.info("bot_stopped")


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
