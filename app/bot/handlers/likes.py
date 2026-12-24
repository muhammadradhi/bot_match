"""Likes You: incoming like notifications, queue, view, Love, and Pass."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from app.bot.container import AppServices
from app.bot.keyboards.common import like_profile_nav_keyboard, likes_nav_keyboard
from app.bot.keyboards.discovery import (
    incoming_like_profile_keyboard,
    incoming_likes_list_keyboard,
)
from app.bot.states.registration import MenuStates
from app.bot.utils.formatting import profile_caption
from app.bot.utils.notifications import notify_incoming_like, notify_match, send_profile_photo
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import INCOMING_LIKES_PAGE_SIZE
from app.core.exceptions import TelMatchError, UsernameRequired
from app.database.models import User
from app.modules.profiles.schemas import ProfileInfo

router = Router(name="likes")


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
        "Pilih Mau lihat untuk membuka profil pengirimnya."
    )


async def _answer_error(callback: CallbackQuery, exc: TelMatchError) -> None:
    await callback.answer(str(exc), show_alert=True)
    if isinstance(exc, UsernameRequired):
        await send_username_required(callback.bot, callback.from_user.id)


async def send_incoming_likes_list(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    *,
    page: int = 0,
    state: FSMContext | None = None,
) -> None:
    if not has_valid_username(user.telegram_username):
        await send_username_required(bot, chat_id)
        return
    try:
        views, resolved_page, total = await _load_page(user.id, page, app)
    except TelMatchError as exc:
        if state is not None:
            await state.set_state(MenuStates.likes)
            await state.set_data({"page": page})
        await bot.send_message(
            chat_id,
            escape(str(exc), quote=False),
            reply_markup=likes_nav_keyboard(),
        )
        return
    if state is not None:
        await state.set_state(MenuStates.likes)
        await state.set_data({"page": resolved_page})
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
    await bot.send_message(
        chat_id,
        "Gunakan tombol navigasi di bawah atau pilih Mau lihat pada daftar.",
        reply_markup=likes_nav_keyboard(),
    )


async def send_incoming_like_profile(
    bot: Bot,
    chat_id: int,
    user: User,
    like_id: int,
    page: int,
    app: AppServices,
    *,
    state: FSMContext | None = None,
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
    if state is not None:
        await state.set_state(MenuStates.like_profile)
        await state.set_data({"like_id": like_id, "page": page})
    await send_profile_photo(
        bot,
        chat_id,
        info,
        caption=caption,
        reply_markup=incoming_like_profile_keyboard(like_id, page=page),
    )
    await bot.send_message(
        chat_id,
        "Gunakan tombol navigasi di bawah atau pilih aksi pada profil.",
        reply_markup=like_profile_nav_keyboard(),
    )
    return True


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
    callback: CallbackQuery, user: User, app: AppServices
) -> None:
    like_id = _parse_positive_int((callback.data or "").removeprefix("likes:love:"))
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
    try:
        result = await app.likes_service.like_user(user.id, incoming.sender_user_id)
    except TelMatchError as exc:
        await _answer_error(callback, exc)
        return
    if result.match_created and result.match_id is not None:
        await notify_match(callback.bot, app.matching_service, result.match_id)
        await callback.answer("💗 Kamu saling Love!")
        return
    if (
        result.new_like
        and result.like_id is not None
        and result.receiver_telegram_id is not None
    ):
        await notify_incoming_like(
            callback.bot, result.receiver_telegram_id, result.like_id
        )
    if result.already_liked:
        await callback.answer("Kamu sudah menyukai profil ini.")
        return
    await callback.answer("💗 Love tersimpan.")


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
    try:
        incoming = await app.likes_service.get_incoming_like(user.id, like_id)
    except TelMatchError as exc:
        await _answer_error(callback, exc)
        return
    if incoming is None:
        await callback.answer("Like ini sudah tidak berlaku.", show_alert=True)
        return
    try:
        await app.likes_service.pass_user(user.id, incoming.sender_user_id)
    except TelMatchError as exc:
        await _answer_error(callback, exc)
        return
    await callback.answer("👎 Profil di-Pass.")
    await state.set_state(MenuStates.likes)
    await state.set_data({"page": 0})
    await callback.bot.send_message(
        callback.from_user.id,
        "Profil di-Pass. Like ini tidak akan muncul lagi di Likes You.",
        reply_markup=likes_nav_keyboard(),
    )
    await send_incoming_likes_list(
        callback.bot, callback.from_user.id, user, app, page=0, state=state
    )
