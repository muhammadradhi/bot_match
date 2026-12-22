"""Block list, blocked-user detail, and unblock confirmation flow."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.keyboards.common import back_to_menu_keyboard
from app.bot.keyboards.moderation import (
    block_list_keyboard,
    blocked_user_detail_keyboard,
    unblock_confirm_keyboard,
)
from app.bot.keyboards.reply import remove_keyboard
from app.bot.states.registration import MenuStates
from app.bot.utils.formatting import profile_caption
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.notifications import send_profile_photo
from app.core.constants import BLOCK_LIST_PAGE_SIZE
from app.core.exceptions import TelMatchError
from app.database.models import User

router = Router(name="blocks")


def _parse_int(value: str) -> int | None:
    try:
        parsed = int(value)
    except ValueError:
        return None
    if parsed < 0:
        return None
    return parsed


def _target_and_page(callback: CallbackQuery, prefix: str) -> tuple[int, int] | None:
    data = callback.data or ""
    if not data.startswith(prefix):
        return None
    parts = data[len(prefix) :].split(":")
    if len(parts) != 2:
        return None
    target_id = _parse_int(parts[0])
    page = _parse_int(parts[1])
    if target_id is None or page is None:
        return None
    return target_id, page


async def _load_page(
    user_id: int, page: int, app: AppServices
) -> tuple[list, int, int]:
    views, total = await app.moderation_service.list_blocked_users(
        user_id,
        limit=BLOCK_LIST_PAGE_SIZE,
        offset=page * BLOCK_LIST_PAGE_SIZE,
    )
    if total == 0:
        return [], 0, 0
    last_page = (total - 1) // BLOCK_LIST_PAGE_SIZE
    if page > last_page:
        page = last_page
        views, total = await app.moderation_service.list_blocked_users(
            user_id,
            limit=BLOCK_LIST_PAGE_SIZE,
            offset=page * BLOCK_LIST_PAGE_SIZE,
        )
    return views, page, total


def _list_text(views: list, *, page: int, total: int) -> str:
    total_pages = max(1, (total + BLOCK_LIST_PAGE_SIZE - 1) // BLOCK_LIST_PAGE_SIZE)
    if not views:
        return (
            "<b>Daftar Blokir</b>\n\n"
            "Belum ada pengguna yang kamu blokir."
        )
    lines = [
        "<b>Daftar Blokir</b>",
        "",
        f"Halaman {page + 1}/{total_pages} • Total: {total}",
        "",
        "Pilih nomor pengguna untuk melihat detail atau membuka blokir.",
    ]
    for index, item in enumerate(views, start=1):
        profile = item.profile
        lines.append(
            f"{index}. {escape(profile.name, quote=False)} — "
            f"{escape(profile.faculty, quote=False)}, {profile.academic_year}"
        )
    lines.extend(
        [
            "",
            "Membuka blokir tidak mengembalikan match, kontak, atau pesan dari "
            "match sebelumnya.",
        ]
    )
    return "\n".join(lines)


async def send_block_list(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    *,
    page: int = 0,
    state: FSMContext | None = None,
) -> None:
    try:
        views, resolved_page, total = await _load_page(user.id, page, app)
    except TelMatchError as exc:
        if state is not None:
            await state.clear()
        await bot.send_message(
            chat_id,
            escape(str(exc), quote=False),
            reply_markup=back_to_menu_keyboard(),
        )
        return
    if not views:
        if state is not None:
            await state.set_state(MenuStates.main)
            await state.set_data({})
        await bot.send_message(
            chat_id,
            _list_text(views, page=resolved_page, total=total),
            reply_markup=back_to_menu_keyboard(),
        )
        return
    has_prev = resolved_page > 0
    has_next = (resolved_page + 1) * BLOCK_LIST_PAGE_SIZE < total
    items = [(item.user_id, item.profile.name) for item in views]
    if state is not None:
        await state.set_state(MenuStates.blocks)
        await state.set_data(
            {
                "blocked_ids": [item.user_id for item in views],
                "page": resolved_page,
            }
        )
    await bot.send_message(
        chat_id,
        _list_text(views, page=resolved_page, total=total),
        reply_markup=block_list_keyboard(
            items,
            page=resolved_page,
            has_prev=has_prev,
            has_next=has_next,
        ),
    )


async def send_blocked_user_detail(
    bot: Bot,
    chat_id: int,
    user: User,
    blocked_user_id: int,
    page: int,
    app: AppServices,
) -> bool:
    try:
        view = await app.moderation_service.get_blocked_user(user.id, blocked_user_id)
    except TelMatchError as exc:
        await bot.send_message(
            chat_id,
            escape(str(exc), quote=False),
            reply_markup=back_to_menu_keyboard(),
        )
        return False
    if view is None:
        return False
    caption = profile_caption(
        view.profile,
        heading="<b>Detail Pengguna Diblokir</b>",
    )
    await send_profile_photo(
        bot,
        chat_id,
        view.profile,
        caption=(
            f"{caption}\n\n"
            "Pengguna ini ada dalam daftar blokir kamu. Membuka blokir tidak "
            "mengembalikan match, kontak, atau pesan dari match sebelumnya."
        ),
        reply_markup=blocked_user_detail_keyboard(blocked_user_id, page=page),
    )
    return True


async def send_unblock_confirmation(
    bot: Bot,
    chat_id: int,
    user: User,
    blocked_user_id: int,
    page: int,
    app: AppServices,
) -> bool:
    try:
        view = await app.moderation_service.get_blocked_user(user.id, blocked_user_id)
    except TelMatchError as exc:
        await bot.send_message(
            chat_id,
            escape(str(exc), quote=False),
            reply_markup=back_to_menu_keyboard(),
        )
        return False
    if view is None:
        return False
    caption = profile_caption(
        view.profile,
        heading="<b>Konfirmasi Buka Blokir</b>",
    )
    await send_profile_photo(
        bot,
        chat_id,
        view.profile,
        caption=(
            f"{caption}\n\n"
            "Yakin ingin membuka blokir pengguna ini? Match lama, kontak, dan "
            "pesan dari match sebelumnya tidak akan dikembalikan."
        ),
        reply_markup=unblock_confirm_keyboard(blocked_user_id, page=page),
    )
    return True


@router.callback_query(F.data == "menu:blocks")
async def handle_block_list_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    await callback.answer()
    await send_block_list(
        callback.bot, callback.from_user.id, user, app, state=state
    )


@router.message(MenuStates.blocks, F.text, ~F.text.startswith("/"))
async def handle_block_list_text(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    text = (message.text or "").strip()
    if text in {"Kembali", "Menu Utama"}:
        await send_main_menu(
            message.bot, message.chat.id, app, user, state=state
        )
        return
    data = await state.get_data()
    blocked_ids = data.get("blocked_ids")
    page = data.get("page", 0)
    if not isinstance(page, int):
        page = 0
    if text == "Sebelumnya":
        await send_block_list(
            message.bot,
            message.chat.id,
            user,
            app,
            page=max(0, page - 1),
            state=state,
        )
        return
    if text == "Berikutnya":
        await send_block_list(
            message.bot,
            message.chat.id,
            user,
            app,
            page=page + 1,
            state=state,
        )
        return
    if isinstance(blocked_ids, list) and text.isdigit():
        number = int(text)
        if 1 <= number <= len(blocked_ids):
            target_id = blocked_ids[number - 1]
            if isinstance(target_id, int):
                await state.clear()
                await message.answer(
                    "Memuat detail pengguna...", reply_markup=remove_keyboard()
                )
                shown = await send_blocked_user_detail(
                    message.bot,
                    message.chat.id,
                    user,
                    target_id,
                    page,
                    app,
                )
                if shown:
                    return
                await message.answer("Pengguna tidak ditemukan.")
                await send_block_list(
                    message.bot,
                    message.chat.id,
                    user,
                    app,
                    page=page,
                    state=state,
                )
                return
    await message.answer(
        "Pilihan tidak dikenal. Pilih nomor pengguna yang tersedia atau tekan tombol."
    )
    await send_block_list(
        message.bot,
        message.chat.id,
        user,
        app,
        page=page,
        state=state,
    )


@router.callback_query(F.data.startswith("blocks:page:"))
async def handle_block_list_page(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    page = _parse_int((callback.data or "").removeprefix("blocks:page:"))
    if page is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    await state.clear()
    await callback.answer()
    await send_block_list(
        callback.bot, callback.from_user.id, user, app, page=page, state=state
    )


@router.callback_query(F.data.startswith("blocks:view:"))
async def handle_blocked_user_view(
    callback: CallbackQuery, user: User, app: AppServices
) -> None:
    parsed = _target_and_page(callback, "blocks:view:")
    if parsed is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    target_id, page = parsed
    try:
        view = await app.moderation_service.get_blocked_user(user.id, target_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if view is None:
        await callback.answer(
            "Pengguna tidak ada dalam daftar blokir kamu.", show_alert=True
        )
        return
    await callback.answer()
    await send_blocked_user_detail(
        callback.bot, callback.from_user.id, user, target_id, page, app
    )


@router.callback_query(F.data.startswith("blocks:unblock_ask:"))
async def handle_unblock_ask(
    callback: CallbackQuery, user: User, app: AppServices
) -> None:
    parsed = _target_and_page(callback, "blocks:unblock_ask:")
    if parsed is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    target_id, page = parsed
    try:
        view = await app.moderation_service.get_blocked_user(user.id, target_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if view is None:
        await callback.answer(
            "Pengguna tidak ada dalam daftar blokir kamu.", show_alert=True
        )
        return
    await callback.answer()
    await send_unblock_confirmation(
        callback.bot, callback.from_user.id, user, target_id, page, app
    )


@router.callback_query(F.data.startswith("blocks:unblock:"))
async def handle_unblock(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    parsed = _target_and_page(callback, "blocks:unblock:")
    if parsed is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    target_id, page = parsed
    try:
        view = await app.moderation_service.get_blocked_user(user.id, target_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if view is None:
        await callback.answer(
            "Pengguna tidak ada dalam daftar blokir kamu.", show_alert=True
        )
        return
    try:
        removed = await app.moderation_service.unblock_user(user.id, target_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if not removed:
        await callback.answer(
            "Pengguna sudah tidak ada dalam daftar blokir.", show_alert=True
        )
        await send_block_list(
            callback.bot,
            callback.from_user.id,
            user,
            app,
            page=page,
            state=state,
        )
        return
    await callback.answer("Blokir dibuka.")
    name = escape(view.profile.name, quote=False)
    await callback.bot.send_message(
        callback.from_user.id,
        f"Blokir terhadap <b>{name}</b> telah dibuka.\n\n"
        "Match lama, kontak, dan pesan dari match sebelumnya tidak dikembalikan.",
    )
    await send_block_list(
        callback.bot,
        callback.from_user.id,
        user,
        app,
        page=page,
        state=state,
    )
