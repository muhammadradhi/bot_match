"""Dispatcher assembly for the Telegram bot."""

from __future__ import annotations

from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.container import AppServices
from app.bot.handlers import (
    blocks,
    discovery,
    fallback,
    filters,
    matches,
    profile,
    reports,
    settings,
    start,
    verification,
)
from app.bot.handlers.errors import handle_errors
from app.bot.middlewares.user import UserContextMiddleware


def create_dispatcher(app: AppServices) -> Dispatcher:
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["app"] = app

    middleware = UserContextMiddleware(app.auth_service)
    dispatcher.message.outer_middleware(middleware)
    dispatcher.callback_query.outer_middleware(middleware)

    dispatcher.include_routers(
        start.router,
        verification.router,
        profile.router,
        discovery.router,
        filters.router,
        reports.router,
        matches.router,
        blocks.router,
        settings.router,
        fallback.router,
    )
    dispatcher.errors.register(handle_errors)
    return dispatcher
