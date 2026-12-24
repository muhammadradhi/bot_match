"""/start command and onboarding routing."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import CommandStart, StateFilter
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
from app.bot.keyboards.common import main_menu_keyboard, start_keyboard
from app.bot.keyboards.reply import remove_keyboard
from app.bot.states.registration import MenuStates, ProfileWizardStates
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.profile_flow import continue_wizard, send_profile_view, start_wizard
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import (
    MAIN_MENU_LABEL,
    NAV_BLOCKS_LABEL,
    NAV_DISCOVER_LABEL,
    NAV_FILTERS_LABEL,
    NAV_LIKES_LABEL,
    NAV_MATCHES_LABEL,
    NAV_PROFILE_LABEL,
    NAV_SETTINGS_LABEL,
    WIZARD_BACK_LABEL,
    WIZARD_CANCEL_LABEL,
    VerificationStatus,
    is_post_delete_create_text,
    is_post_delete_later_text,
    is_start_text,
)
from app.database.models import User

router = Router(name="start")

_PROFILE_WIZARD_STATE_NAMES = {
    wizard_state.state for wizard_state in ProfileWizardStates.__all_states__
}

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

    # If user has a profile, continue the wizard only when they are actually
    # in a profile wizard state. Other states (e.g. MenuStates.main set by the
    # main menu, or a match notification arriving mid-flow) must not restart
    # photo onboarding.
    current_state = await state.get_state()
    if current_state in _PROFILE_WIZARD_STATE_NAMES:
        await continue_wizard(bot, chat_id, state, app)
        return

    # Profile exists and user is not in wizard state — show main menu.
    await state.clear()
    if previous_state is not None and previous_state != MenuStates.main.state:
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


@router.message(StateFilter(None), F.text.func(is_post_delete_create_text))
async def handle_post_delete_create_account(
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


@router.message(MenuStates.main, F.text.regexp(r"^\d+$"))
async def handle_main_menu_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    number = int((message.text or "").strip())
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    action = _MAIN_MENU_ACTIONS.get(number)
    if action is None:
        await message.answer("Pilihan tidak dikenal. Ketik angka 1-7 atau tekan tombol menu.")
        await send_main_menu(message.bot, message.chat.id, app, user, state=state)
        return
    await state.clear()
    if action == "discover":
        await message.answer("Memuat profil...", reply_markup=remove_keyboard())
        await send_next_candidate(message.bot, message.chat.id, user, app)
    elif action == "filters":
        await send_filters_summary(
            message.bot, message.chat.id, user, app, state=state
        )
    elif action == "profile":
        await message.answer("Memuat profil...", reply_markup=remove_keyboard())
        shown = await send_profile_view(message.bot, message.chat.id, user.id, app)
        if not shown:
            await start_wizard(message.bot, message.chat.id, state, app)
    elif action == "matches":
        await send_matches_list(
            message.bot, message.chat.id, user, app, state=state
        )
    elif action == "likes":
        from app.bot.handlers.likes import send_incoming_likes_list

        await message.answer(
            "Memuat Likes You...", reply_markup=remove_keyboard()
        )
        await send_incoming_likes_list(message.bot, message.chat.id, user, app)
    elif action == "blocks":
        await send_block_list(
            message.bot, message.chat.id, user, app, state=state
        )
    else:
        await message.answer("Memuat pengaturan...", reply_markup=remove_keyboard())
        await show_settings(message.bot, message.chat.id, user, app)


@router.message(MenuStates.main, F.text == MAIN_MENU_LABEL)
async def handle_main_menu_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(MenuStates.main, F.text == NAV_DISCOVER_LABEL)
async def handle_discover_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    await message.answer("Memuat profil...", reply_markup=remove_keyboard())
    await send_next_candidate(message.bot, message.chat.id, user, app)


@router.message(MenuStates.main, F.text == NAV_FILTERS_LABEL)
async def handle_filters_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    await send_filters_summary(
        message.bot, message.chat.id, user, app, state=state
    )


@router.message(MenuStates.main, F.text == NAV_PROFILE_LABEL)
async def handle_profile_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    await message.answer("Memuat profil...", reply_markup=remove_keyboard())
    shown = await send_profile_view(message.bot, message.chat.id, user.id, app)
    if not shown:
        await start_wizard(message.bot, message.chat.id, state, app)


@router.message(MenuStates.main, F.text == NAV_MATCHES_LABEL)
async def handle_matches_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    await send_matches_list(
        message.bot, message.chat.id, user, app, state=state
    )


@router.message(MenuStates.main, F.text == NAV_LIKES_LABEL)
async def handle_likes_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    from app.bot.handlers.likes import send_incoming_likes_list

    await message.answer(
        "Memuat Likes You...", reply_markup=remove_keyboard()
    )
    await send_incoming_likes_list(message.bot, message.chat.id, user, app)


@router.message(MenuStates.main, F.text == NAV_BLOCKS_LABEL)
async def handle_blocks_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    await send_block_list(
        message.bot, message.chat.id, user, app, state=state
    )


@router.message(MenuStates.main, F.text == NAV_SETTINGS_LABEL)
async def handle_settings_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    await show_settings(message.bot, message.chat.id, user, app)


@router.message(MenuStates.main, F.text == WIZARD_BACK_LABEL)
async def handle_wizard_back_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.set_state(MenuStates.main)
    await state.set_data({})
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(MenuStates.main, F.text == WIZARD_CANCEL_LABEL)
async def handle_wizard_cancel_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    await message.answer(
        "Pembuatan profil dibatalkan.\n\nKetik angka 1-7 atau tekan tombol untuk melanjutkan.",
        reply_markup=main_menu_keyboard(),
    )


@router.message(MenuStates.main, ~F.text.startswith("/"))
async def handle_main_menu_invalid(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await message.answer("Pilihan tidak dikenal. Ketik angka 1-7 atau tekan tombol menu.")
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(StateFilter(None), F.text.func(is_post_delete_later_text))
async def handle_post_delete_later(
    message: Message,
    state: FSMContext,
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    await state.clear()
    keyboard = start_keyboard()
    await message.answer(
        "Baik. Kamu tidak masuk ke proses pendaftaran. Ketik /start kapan saja "
        "untuk membuat akun baru.",
        reply_markup=keyboard,
    )


@router.message(StateFilter(None), F.text.func(is_start_text))
async def handle_start_text(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    """Tombol ReplyKeyboard \"Start\" menjalankan entry flow yang sama dengan /start.

    Mematuhi status registrasi dan verifikasi pengguna: tidak melewati verifikasi,
    tidak membuat submission baru secara tidak sengaja, dan tidak membuat akun
    duplikat (akun yang sudah dihapus tidak dipulihkan; middleware menanggani
    identitas baru).
    """
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    await state.clear()
    await route_onboarding(message.bot, message.chat.id, state, user, app)