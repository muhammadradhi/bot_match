"""Dispatcher assembly for the Telegram bot."""

from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.container import AppServices
from app.bot.handlers import (
    actions,
    blocks,
    discovery,
    fallback,
    feedback,
    filters,
    likes,
    matches,
    navigation,
    profile,
    reports,
    settings,
    start,
    username,
    verification,
)
from app.bot.handlers.errors import handle_errors
from app.bot.middlewares.user import UserContextMiddleware


def create_dispatcher(app: AppServices, *, admin_notifier_bot: Bot | None = None) -> Dispatcher:
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["app"] = app
    dispatcher["admin_notifier_bot"] = admin_notifier_bot

    middleware = UserContextMiddleware(app.auth_service)
    dispatcher.message.outer_middleware(middleware)
    dispatcher.callback_query.outer_middleware(middleware)

    dispatcher.include_routers(
        start.router,
        username.router,
        verification.router,
        profile.router,
        discovery.router,
        likes.router,
        filters.router,
        reports.router,
        feedback.router,
        matches.router,
        blocks.router,
        settings.router,
        navigation.router,
        actions.router,
        fallback.router,
    )
    dispatcher.errors.register(handle_errors)
    return dispatcher
