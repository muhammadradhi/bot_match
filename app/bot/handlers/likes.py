"""Likes You: incoming like notifications, queue, view, Love, and Pass."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.keyboards.common import like_profile_nav_keyboard, likes_nav_keyboard
from app.bot.keyboards.discovery import incoming_likes_list_keyboard
from app.bot.states.registration import MenuStates
from app.bot.utils.formatting import profile_caption
from app.bot.utils.notifications import notify_incoming_like, notify_match, send_profile_photo
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import (
    BACK_TO_LIST_LABEL,
    INCOMING_LIKES_PAGE_SIZE,
    LIKE_PROFILE_BACK_LABEL,
    LIKE_PROFILE_HOME_LABEL,
    LIKE_PROFILE_LOVE_LABEL,
    LIKE_PROFILE_PASS_LABEL,
    MAIN_MENU_LABEL,
)
from app.core.exceptions import TelMatchError, UsernameRequired
from app.database.models import User
from app.modules.profiles.schemas import ProfileInfo

router = Router(name="likes")

_LIKE_PROFILE_PROMPT = "Pilih aksi untuk profil ini:"
_LIKES_LIST_NAV_PROMPT = "Likes You — gunakan tombol navigasi di bawah."


def _parse_positive_int(value: str) -> int | None:
    try:
        parsed = int(value)
    except ValueError:
        return None
    if parsed <= 0:
        return None
    return parsed


def _parse_page(value: str) -> int | None:
    try:
        parsed = int(value)
    except ValueError:
        return None
    if parsed < 0:
        return None
    return parsed


def _page_from_data(data: dict) -> int:
    page = data.get("page", 0)
    return page if isinstance(page, int) and page >= 0 else 0


async def _load_page(
    user_id: int, page: int, app: AppServices
) -> tuple[list, int, int]:
    views, total = await app.likes_service.list_incoming_likes(
        user_id,
        limit=INCOMING_LIKES_PAGE_SIZE,
        offset=page * INCOMING_LIKES_PAGE_SIZE,
    )
    if total == 0:
        return [], 0, 0
    last_page = (total - 1) // INCOMING_LIKES_PAGE_SIZE
    if page > last_page:
        page = last_page
        views, total = await app.likes_service.list_incoming_likes(
            user_id,
            limit=INCOMING_LIKES_PAGE_SIZE,
            offset=page * INCOMING_LIKES_PAGE_SIZE,
        )
    return views, page, total


def _list_text(views: list, *, page: int, total: int) -> str:
    if not views:
        return (
            "<b>Likes You</b>\n\n"
            "Belum ada Like masuk yang menunggu. Like baru akan muncul di sini."
        )
    total_pages = max(1, (total + INCOMING_LIKES_PAGE_SIZE - 1) // INCOMING_LIKES_PAGE_SIZE)
    return (
        "<b>Likes You</b>\n\n"
        f"Halaman {page + 1}/{total_pages} • Total: {total}\n\n"
        "Ada yang Like kamu nih! 💗\n"
        "Pilih nomor Like untuk membuka profil pengirimnya."
    )


async def _answer_error(callback: CallbackQuery, exc: TelMatchError) -> None:
    await callback.answer(str(exc), show_alert=True)
    if isinstance(exc, UsernameRequired):
        await send_username_required(callback.bot, callback.from_user.id)


async def _answer_message_error(message: Message, exc: TelMatchError) -> None:
    if isinstance(exc, UsernameRequired):
        await send_username_required(message.bot, message.chat.id)
        return
    await message.answer(escape(str(exc), quote=False))


async def send_incoming_likes_list(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    *,
    page: int = 0,
    state: FSMContext,
) -> None:
    if not has_valid_username(user.telegram_username):
        await send_username_required(bot, chat_id)
        return
    try:
        views, resolved_page, total = await _load_page(user.id, page, app)
    except TelMatchError as exc:
        await state.set_state(MenuStates.likes)
        await state.set_data({"page": page})
        await bot.send_message(
            chat_id,
            escape(str(exc), quote=False),
            reply_markup=likes_nav_keyboard(),
        )
        return
    await state.set_state(MenuStates.likes)
    await state.set_data(
        {
            "page": resolved_page,
            "like_ids": [view.like_id for view in views],
        }
    )
    if not views:
        await bot.send_message(
            chat_id,
            _list_text(views, page=resolved_page, total=total),
            reply_markup=likes_nav_keyboard(),
        )
        return
    has_prev = resolved_page > 0
    has_next = (resolved_page + 1) * INCOMING_LIKES_PAGE_SIZE < total
    await bot.send_message(
        chat_id,
        _list_text(views, page=resolved_page, total=total),
        reply_markup=incoming_likes_list_keyboard(
            [view.like_id for view in views],
            page=resolved_page,
            has_prev=has_prev,
            has_next=has_next,
        ),
    )


async def send_incoming_like_profile(
    bot: Bot,
    chat_id: int,
    user: User,
    like_id: int,
    page: int,
    app: AppServices,
    *,
    state: FSMContext,
) -> bool:
    try:
        incoming = await app.likes_service.get_incoming_like(user.id, like_id)
    except TelMatchError:
        return False
    if incoming is None:
        return False
    profile = await app.profile_service.get_profile(incoming.sender_user_id)
    if profile is None:
        return False
    info = ProfileInfo.from_profile(profile)
    note = incoming.note or ""
    caption = profile_caption(info, heading="<b>Profil Like Masuk</b>")
    if note:
        caption += (
            f"\n\n<b>Catatan dari pengirim:</b>\n{escape(note, quote=False)}"
        )
    await state.set_state(MenuStates.like_profile)
    await state.set_data({"like_id": like_id, "page": page})
    await send_profile_photo(
        bot,
        chat_id,
        info,
        caption=caption,
        reply_markup=None,
    )
    await bot.send_message(
        chat_id,
        _LIKE_PROFILE_PROMPT,
        reply_markup=like_profile_nav_keyboard(),
    )
    return True


async def _like_incoming(
    bot: Bot,
    user: User,
    like_id: int,
    app: AppServices,
) -> tuple[str, str]:
    incoming = await app.likes_service.get_incoming_like(user.id, like_id)
    if incoming is None:
        return "stale", "Like ini sudah tidak berlaku."
    result = await app.likes_service.like_user(
        user.id,
        incoming.sender_user_id,
        accept_incoming_like=True,
    )
    if result.match_created and result.match_id is not None:
        await notify_match(bot, app.matching_service, result.match_id)
        return "match", "💗 Kamu saling Love!"
    if (
        result.new_like
        and result.like_id is not None
        and result.receiver_telegram_id is not None
    ):
        await notify_incoming_like(bot, result.receiver_telegram_id, result.like_id)
    if result.already_liked:
        return "already_liked", "Kamu sudah menyukai profil ini."
    return "liked", "💗 Love tersimpan."


async def _pass_incoming(
    user: User,
    like_id: int,
    app: AppServices,
) -> tuple[str, str]:
    incoming = await app.likes_service.get_incoming_like(user.id, like_id)
    if incoming is None:
        return "stale", "Like ini sudah tidak berlaku."
    await app.likes_service.pass_user(user.id, incoming.sender_user_id)
    return "passed", "👎 Profil di-Pass."


@router.message(MenuStates.likes, F.text.regexp(r"^\d+$"))
async def handle_likes_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    data = await state.get_data()
    like_ids = data.get("like_ids", [])
    page = _page_from_data(data)
    try:
        number = int((message.text or "").strip())
    except ValueError:
        return
    if not isinstance(like_ids, list) or not 1 <= number <= len(like_ids):
        await message.answer(
            "Pilihan tidak dikenal. Pilih nomor Like yang tersedia atau tekan tombol menu."
        )
        return
    like_id = like_ids[number - 1]
    if not isinstance(like_id, int):
        await message.answer("Like ini sudah tidak berlaku.")
        await send_incoming_likes_list(
            message.bot, message.chat.id, user, app, page=page, state=state
        )
        return
    shown = await send_incoming_like_profile(
        message.bot,
        message.chat.id,
        user,
        like_id,
        page,
        app,
        state=state,
    )
    if not shown:
        await message.answer("Like ini sudah tidak berlaku.")
        await send_incoming_likes_list(
            message.bot, message.chat.id, user, app, page=page, state=state
        )


@router.message(MenuStates.likes, F.text == "Lanjut ➡️")
async def handle_likes_next_page(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    page = _page_from_data(await state.get_data())
    await send_incoming_likes_list(
        message.bot, message.chat.id, user, app, page=page + 1, state=state
    )


@router.message(MenuStates.likes, F.text == "⬅️ Kembali")
async def handle_likes_prev_page(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    page = _page_from_data(await state.get_data())
    await send_incoming_likes_list(
        message.bot,
        message.chat.id,
        user,
        app,
        page=max(0, page - 1),
        state=state,
    )


@router.message(
    MenuStates.likes,
    F.text.in_({LIKE_PROFILE_HOME_LABEL, MAIN_MENU_LABEL}),
)
async def handle_likes_main_menu(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    from app.bot.utils.navigation import send_main_menu

    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.callback_query(F.data == "menu:likes")
async def handle_likes_menu(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    await callback.answer()
    await send_incoming_likes_list(
        callback.bot, callback.from_user.id, user, app, page=0, state=state
    )


@router.callback_query(F.data.startswith("likes:page:"))
async def handle_likes_page(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    page = _parse_page((callback.data or "").removeprefix("likes:page:"))
    if page is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    await callback.answer()
    await send_incoming_likes_list(
        callback.bot, callback.from_user.id, user, app, page=page, state=state
    )


@router.message(
    MenuStates.like_profile,
    F.text.in_({LIKE_PROFILE_BACK_LABEL, BACK_TO_LIST_LABEL}),
)
async def handle_like_profile_back(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    page = _page_from_data(await state.get_data())
    await send_incoming_likes_list(
        message.bot, message.chat.id, user, app, page=page, state=state
    )


@router.message(MenuStates.like_profile, F.text.in_({LIKE_PROFILE_HOME_LABEL, MAIN_MENU_LABEL}))
async def handle_like_profile_home(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    from app.bot.utils.navigation import send_main_menu

    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(MenuStates.like_profile, F.text == LIKE_PROFILE_LOVE_LABEL)
async def handle_like_profile_love_text(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    data = await state.get_data()
    like_id = data.get("like_id")
    page = _page_from_data(data)
    if not isinstance(like_id, int) or like_id <= 0:
        await message.answer("Like ini sudah tidak berlaku.")
        await send_incoming_likes_list(
            message.bot, message.chat.id, user, app, page=page, state=state
        )
        return
    try:
        _, text = await _like_incoming(message.bot, user, like_id, app)
    except TelMatchError as exc:
        await _answer_message_error(message, exc)
        return
    await message.answer(text)
    await send_incoming_likes_list(
        message.bot, message.chat.id, user, app, page=page, state=state
    )


@router.message(MenuStates.like_profile, F.text == LIKE_PROFILE_PASS_LABEL)
async def handle_like_profile_pass_text(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    data = await state.get_data()
    like_id = data.get("like_id")
    page = _page_from_data(data)
    if not isinstance(like_id, int) or like_id <= 0:
        await message.answer("Like ini sudah tidak berlaku.")
        await send_incoming_likes_list(
            message.bot, message.chat.id, user, app, page=page, state=state
        )
        return
    try:
        status, text = await _pass_incoming(user, like_id, app)
    except TelMatchError as exc:
        await _answer_message_error(message, exc)
        return
    if status == "passed":
        await message.answer(
            "Profil di-Pass. Like ini tidak akan muncul lagi di Likes You."
        )
    else:
        await message.answer(text)
    await send_incoming_likes_list(
        message.bot, message.chat.id, user, app, page=page, state=state
    )


@router.callback_query(F.data.startswith("likes:view:"))
async def handle_likes_view(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 4:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    like_id = _parse_positive_int(parts[2])
    page = _parse_page(parts[3])
    if like_id is None or page is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    if not has_valid_username(user.telegram_username):
        await callback.answer("Username Telegram wajib diatur terlebih dahulu.", show_alert=True)
        await send_username_required(callback.bot, callback.from_user.id)
        return
    shown = await send_incoming_like_profile(
        callback.bot,
        callback.from_user.id,
        user,
        like_id,
        page,
        app,
        state=state,
    )
    if not shown:
        await callback.answer("Like ini sudah tidak berlaku.", show_alert=True)
        return
    await callback.answer()


@router.callback_query(F.data.startswith("likes:nope:"))
async def handle_likes_nope(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    like_id = _parse_positive_int((callback.data or "").removeprefix("likes:nope:"))
    if like_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        incoming = await app.likes_service.get_incoming_like(user.id, like_id)
    except TelMatchError as exc:
        await _answer_error(callback, exc)
        return
    if incoming is None:
        await callback.answer("Like ini sudah tidak berlaku.", show_alert=True)
        return
    await callback.answer("Oke, Like ini tetap tersimpan di Likes You.")
    await state.set_state(MenuStates.likes)
    await state.set_data({"page": 0})
    await callback.bot.send_message(
        callback.from_user.id,
        "Oke! Kamu bisa melihat Like masuk kapan saja melalui menu Likes You.",
        reply_markup=likes_nav_keyboard(),
    )


@router.callback_query(F.data.startswith("likes:love:"))
async def handle_likes_love(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    like_id = _parse_positive_int((callback.data or "").removeprefix("likes:love:"))
    if like_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    page = _page_from_data(await state.get_data())
    try:
        status, text = await _like_incoming(callback.bot, user, like_id, app)
    except TelMatchError as exc:
        await _answer_error(callback, exc)
        return
    if status == "stale":
        await callback.answer(text, show_alert=True)
    else:
        await callback.answer(text)
    await send_incoming_likes_list(
        callback.bot, callback.from_user.id, user, app, page=page, state=state
    )


@router.callback_query(F.data.startswith("likes:pass:"))
async def handle_likes_pass(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    like_id = _parse_positive_int((callback.data or "").removeprefix("likes:pass:"))
    if like_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    page = _page_from_data(await state.get_data())
    try:
        status, text = await _pass_incoming(user, like_id, app)
    except TelMatchError as exc:
        await _answer_error(callback, exc)
        return
    if status == "stale":
        await callback.answer(text, show_alert=True)
    else:
        await callback.answer("👎 Profil di-Pass.")
        await callback.bot.send_message(
            callback.from_user.id,
            "Profil di-Pass. Like ini tidak akan muncul lagi di Likes You.",
        )
    await send_incoming_likes_list(
        callback.bot, callback.from_user.id, user, app, page=page, state=state
    )
