"""@TMADMN_bot separate Admin Bot entry point."""

from __future__ import annotations

import asyncio

from app.admin_bot.dispatcher import create_admin_dispatcher
from app.bot import create_bot
from app.bot.container import build_services
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger


def _admin_token(settings) -> str:
    configured = settings.admin_bot_token
    if configured is None:
        raise RuntimeError("ADMIN_BOT_TOKEN is required to run TMADMN_bot.")
    token = configured.get_secret_value().strip()
    if not token:
        raise RuntimeError("ADMIN_BOT_TOKEN is required to run TMADMN_bot.")
    return token


def _require_admin_password_hash(settings) -> None:
    configured = settings.admin_bot_password_hash
    if configured is None or not configured.get_secret_value().strip():
        raise RuntimeError("ADMIN_BOT_PASSWORD_HASH is required to run TMADMN_bot.")


async def run() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)

    admin_token = _admin_token(settings)
    if not settings.admin_telegram_ids:
        raise RuntimeError("ADMIN_TELEGRAM_IDS must contain at least one admin.")
    _require_admin_password_hash(settings)

    services = build_services(settings)
    admin_bot = create_bot(admin_token)
    notifier_bot = create_bot(settings.bot_token.get_secret_value())
    dispatcher = create_admin_dispatcher(services, notifier_bot)

    logger.info(
        "admin_bot_starting",
        extra={
            "app_env": settings.app_env,
            "admin_count": len(settings.admin_telegram_ids),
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
            await services.broadcast_service.recover_pending_startups(notifier_bot)
        except Exception:  # noqa: BLE001 - recovery failure must not stop the bot
            logger.exception("startup_recovery_failed")
        announcement_service = getattr(services, "general_announcement_service", None)
        if announcement_service is not None:
            try:
                await announcement_service.recover_interrupted(notifier_bot)
            except Exception:  # noqa: BLE001 - recovery failure must not stop the bot
                logger.exception("general_announcement_recovery_failed")
        await dispatcher.start_polling(
            admin_bot,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    finally:
        await services.database.dispose()
        await admin_bot.session.close()
        await notifier_bot.session.close()
        logger.info("admin_bot_stopped")


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
