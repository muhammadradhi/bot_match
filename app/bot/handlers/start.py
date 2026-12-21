"""/start command and onboarding routing."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.handlers.blocks import send_block_list
from app.bot.handlers.discovery import send_next_candidate
from app.bot.handlers.filters import send_filters_summary
from app.bot.handlers.matches import send_matches_list
from app.bot.handlers.settings import show_settings
from app.bot.handlers.verification import (
    send_verification_intro,
    send_verification_status,
)
from app.bot.keyboards.reply import remove_keyboard
from app.bot.states.registration import MenuStates
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.profile_flow import continue_wizard, send_profile_view, start_wizard
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import VerificationStatus
from app.database.models import User

router = Router(name="start")

_MAIN_MENU_ACTIONS: dict[int, str] = {
    1: "discover",
    2: "filters",
    3: "profile",
    4: "matches",
    5: "likes",
    6: "blocks",
    7: "settings",
}


async def route_onboarding(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if not has_valid_username(user.telegram_username):
        await send_username_required(bot, chat_id)
        return
    previous_state = await state.get_state()
    status = await app.verification_service.get_status(user.id)
    if status is None or status.status is None:
        await send_verification_intro(bot, chat_id, state, app)
        return
    if status.status in {
        VerificationStatus.PENDING_REVIEW.value,
        VerificationStatus.REJECTED.value,
    }:
        await state.clear()
        if previous_state is not None:
            await bot.send_message(
                chat_id=chat_id,
                text="Memuat status verifikasi.",
                reply_markup=remove_keyboard(),
            )
        await send_verification_status(bot, chat_id, user, app)
        return

    profile = await app.profile_service.get_profile(user.id)
    if profile is None:
        await start_wizard(bot, chat_id, state, app)
        return

    # If user has a profile, continue the wizard if they were in the middle
    # of profile completion, rather than clearing state and sending main menu.
    current_state = await state.get_state()
    if current_state:
        await continue_wizard(bot, chat_id, state, app)
        return

    # Profile exists and user is not in wizard state — show main menu.
    await state.clear()
    if previous_state is not None:
        await bot.send_message(
            chat_id=chat_id,
            text="Memuat menu utama.",
            reply_markup=remove_keyboard(),
        )
    await send_main_menu(bot, chat_id, app, user, state=state)


@router.message(CommandStart())
async def handle_start(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    await route_onboarding(message.bot, message.chat.id, state, user, app)


@router.callback_query(F.data == "menu:home")
async def handle_main_menu(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await callback.answer()
    await route_onboarding(callback.bot, callback.from_user.id, state, user, app)


@router.message(MenuStates.main, F.text.regexp(r"^\d+$"))
async def handle_main_menu_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    number = int((message.text or "").strip())
    action = _MAIN_MENU_ACTIONS.get(number)
    if action is None:
        await message.answer("Pilihan tidak dikenal. Ketik angka 1-7 atau tekan tombol menu.")
        await send_main_menu(message.bot, message.chat.id, app, user, state=state)
        return
    await state.clear()
    if action == "discover":
        await send_next_candidate(message.bot, message.chat.id, user, app)
    elif action == "filters":
        await send_filters_summary(message.bot, message.chat.id, user, app)
    elif action == "profile":
        shown = await send_profile_view(message.bot, message.chat.id, user.id, app)
        if not shown:
            await start_wizard(message.bot, message.chat.id, state, app)
    elif action == "matches":
        await send_matches_list(message.bot, message.chat.id, user, app)
    elif action == "likes":
        from app.bot.handlers.likes import send_incoming_likes_list

        await send_incoming_likes_list(message.bot, message.chat.id, user, app)
    elif action == "blocks":
        await send_block_list(message.bot, message.chat.id, user, app)
    else:
        await show_settings(message.bot, message.chat.id, user, app)


@router.message(MenuStates.main, ~F.text.startswith("/"))
async def handle_main_menu_invalid(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await message.answer("Pilihan tidak dikenal. Ketik angka 1-7 atau tekan tombol menu.")
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)
