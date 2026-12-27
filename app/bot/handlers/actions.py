"""Global text actions for unsolicited ReplyKeyboard notifications and labels."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.container import AppServices
from app.bot.handlers.discovery import send_next_candidate
from app.bot.handlers.likes import (
    send_incoming_like_profile,
    send_incoming_likes_list,
)
from app.bot.handlers.matches import send_matches_list
from app.bot.handlers.start import route_onboarding
from app.bot.handlers.verification import (
    send_verification_intro,
    send_verification_status,
)
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import (
    INCOMING_LIKES_PAGE_SIZE,
    LIKE_NOTIFY_NOPE_LABEL,
    LIKE_NOTIFY_VIEW_LABEL,
    MAIN_MENU_LABEL,
    MATCH_NOTIFY_VIEW_LABEL,
    NAV_DISCOVER_LABEL,
    USERNAME_CHECK_LABEL,
    VERIFICATION_CHECK_STATUS_LABEL,
    VERIFICATION_RESUBMIT_LABEL,
    VERIFICATION_START_LABEL,
    VerificationStatus,
)
from app.core.exceptions import TelMatchError
from app.database.models import User

router = Router(name="global_actions")

_HOME_LABELS = {MAIN_MENU_LABEL, "🏠 Menu Utama"}


async def _require_username(
    message: Message, user: User, state: FSMContext
) -> bool:
    if has_valid_username(user.telegram_username):
        return True
    await state.clear()
    await send_username_required(message.bot, message.chat.id)
    return False


@router.message(F.text.in_(_HOME_LABELS))
async def handle_global_home(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    await state.clear()
    await route_onboarding(message.bot, message.chat.id, state, user, app)


@router.message(F.text == NAV_DISCOVER_LABEL)
async def handle_global_discover(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    if not await _require_username(message, user, state):
        return
    await send_next_candidate(message.bot, message.chat.id, user, app, state=state)


@router.message(F.text == MATCH_NOTIFY_VIEW_LABEL)
async def handle_global_view_match(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    if not await _require_username(message, user, state):
        return
    await send_matches_list(
        message.bot, message.chat.id, user, app, state=state
    )


@router.message(F.text == LIKE_NOTIFY_VIEW_LABEL)
async def handle_global_view_latest_like(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    if not await _require_username(message, user, state):
        return
    try:
        _, total = await app.likes_service.list_incoming_likes(
            user.id, limit=1, offset=0
        )
        if total <= 0:
            await send_incoming_likes_list(
                message.bot, message.chat.id, user, app, page=0, state=state
            )
            return
        latest_views, _ = await app.likes_service.list_incoming_likes(
            user.id, limit=1, offset=total - 1
        )
    except TelMatchError as exc:
        await message.answer(escape(str(exc), quote=False))
        return
    if not latest_views:
        await send_incoming_likes_list(
            message.bot, message.chat.id, user, app, page=0, state=state
        )
        return
    page = (total - 1) // INCOMING_LIKES_PAGE_SIZE
    shown = await send_incoming_like_profile(
        message.bot,
        message.chat.id,
        user,
        latest_views[0].like_id,
        page,
        app,
        state=state,
    )
    if not shown:
        await message.answer("Like ini sudah tidak berlaku.")
        await send_incoming_likes_list(
            message.bot, message.chat.id, user, app, page=page, state=state
        )


@router.message(F.text == LIKE_NOTIFY_NOPE_LABEL)
async def handle_global_dismiss_like_notification(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    if not await _require_username(message, user, state):
        return
    await message.answer(
        "Oke! Kamu bisa melihat Like masuk kapan saja melalui menu Likes You."
    )
    await send_incoming_likes_list(
        message.bot, message.chat.id, user, app, page=0, state=state
    )


@router.message(F.text == USERNAME_CHECK_LABEL)
async def handle_global_username_check(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    if not has_valid_username(user.telegram_username):
        await send_username_required(message.bot, message.chat.id)
        return
    await state.clear()
    await route_onboarding(message.bot, message.chat.id, state, user, app)


@router.message(F.text.in_({VERIFICATION_START_LABEL, VERIFICATION_RESUBMIT_LABEL}))
async def handle_global_start_verification(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    if not await _require_username(message, user, state):
        return
    status = await app.verification_service.get_status(user.id)
    if status is not None and status.status == VerificationStatus.PENDING_REVIEW.value:
        await message.answer(
            "Pengajuan kamu masih diperiksa oleh admin."
        )
        await send_verification_status(message.bot, message.chat.id, user, app)
        return
    if status is not None and status.status == VerificationStatus.APPROVED.value:
        await message.answer("Akun kamu sudah terverifikasi.")
        await send_verification_status(message.bot, message.chat.id, user, app)
        return
    await send_verification_intro(
        message.bot, message.chat.id, state, app
    )


@router.message(F.text == VERIFICATION_CHECK_STATUS_LABEL)
async def handle_global_check_verification_status(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    await state.clear()
    await send_verification_status(message.bot, message.chat.id, user, app)
