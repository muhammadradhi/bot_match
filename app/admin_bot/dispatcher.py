"""Dispatcher assembly for the separate Admin Bot."""

from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from app.admin_bot.auth import AdminAuthService
from app.admin_bot.handlers import (
    activity,
    announcements,
    auth,
    fallback,
    feedback,
    menu,
    reports,
    shutdown,
    users,
    verification,
)
from app.admin_bot.middleware import AdminAuthorizationMiddleware
from app.bot.container import AppServices
from app.bot.handlers.errors import handle_errors


def create_admin_dispatcher(app: AppServices, notifier_bot: Bot) -> Dispatcher:
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["app"] = app
    dispatcher["notifier_bot"] = notifier_bot
    admin_auth = AdminAuthService(app.settings)
    dispatcher["admin_auth"] = admin_auth

    middleware = AdminAuthorizationMiddleware(app.settings, admin_auth)
    dispatcher.message.outer_middleware(middleware)
    dispatcher.callback_query.outer_middleware(middleware)

    dispatcher.include_routers(
        auth.router,
        announcements.router,
        shutdown.router,
        menu.router,
        verification.router,
        reports.router,
        users.router,
        feedback.router,
        activity.router,
        fallback.router,
    )
    dispatcher.errors.register(handle_errors)
    return dispatcher
