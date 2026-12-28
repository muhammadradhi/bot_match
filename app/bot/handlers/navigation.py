"""Shared navigation handlers scoped to public browsing states."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.container import AppServices
from app.bot.handlers.blocks import send_block_list
from app.bot.handlers.discovery import send_next_candidate
from app.bot.handlers.feedback import start_feedback_flow
from app.bot.handlers.filters import send_filters_summary
from app.bot.handlers.likes import send_incoming_likes_list
from app.bot.handlers.matches import send_matches_list
from app.bot.handlers.settings import show_settings
from app.bot.states.registration import MenuStates
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.profile_flow import send_profile_view, start_wizard
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import (
    GLOBAL_NAVIGATION_LABELS,
    MAIN_MENU_LABEL,
    NAV_BLOCKS_LABEL,
    NAV_DISCOVER_LABEL,
    NAV_FEEDBACK_LABEL,
    NAV_FILTERS_LABEL,
    NAV_LIKES_LABEL,
    NAV_MATCHES_LABEL,
    NAV_PROFILE_LABEL,
    NAV_SETTINGS_LABEL,
)
from app.database.models import User

router = Router(name="public_navigation")

PUBLIC_NAV_STATES = (
    MenuStates.main,
    MenuStates.discover,
    MenuStates.likes,
    MenuStates.like_profile,
    MenuStates.profile,
    MenuStates.profile_edit,
    MenuStates.settings,
    MenuStates.filters,
    MenuStates.matches,
    MenuStates.match_detail,
    MenuStates.blocks,
    MenuStates.block_detail,
)


async def dispatch_navigation_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
    label: str,
) -> None:
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    if label == MAIN_MENU_LABEL:
        await send_main_menu(message.bot, message.chat.id, app, user, state=state)
    elif label == NAV_DISCOVER_LABEL:
        await send_next_candidate(message.bot, message.chat.id, user, app, state=state)
    elif label == NAV_FILTERS_LABEL:
        await send_filters_summary(message.bot, message.chat.id, user, app, state=state)
    elif label == NAV_PROFILE_LABEL:
        shown = await send_profile_view(message.bot, message.chat.id, user.id, app, state=state)
        if not shown:
            await start_wizard(message.bot, message.chat.id, state, app)
    elif label == NAV_MATCHES_LABEL:
        await send_matches_list(message.bot, message.chat.id, user, app, state=state)
    elif label == NAV_LIKES_LABEL:
        await send_incoming_likes_list(message.bot, message.chat.id, user, app, page=0, state=state)
    elif label == NAV_BLOCKS_LABEL:
        await send_block_list(message.bot, message.chat.id, user, app, state=state)
    elif label == NAV_SETTINGS_LABEL:
        await show_settings(message.bot, message.chat.id, user, app, state=state)
    elif label == NAV_FEEDBACK_LABEL:
        await start_feedback_flow(message.bot, message.chat.id, state)


@router.message(
    StateFilter(*PUBLIC_NAV_STATES),
    F.text.in_(GLOBAL_NAVIGATION_LABELS),
)
async def handle_public_navigation(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    label = (message.text or "").strip()
    await dispatch_navigation_label(message, state, user, app, label)
