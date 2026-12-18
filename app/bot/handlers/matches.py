"""Match list, detail, and unmatch handlers."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.keyboards.common import back_to_menu_keyboard
from app.bot.keyboards.discovery import (
    match_detail_keyboard,
    matches_keyboard,
    unmatch_confirm_keyboard,
)
from app.bot.utils.formatting import match_caption
from app.bot.utils.notifications import safe_delete_message, send_profile_photo
from app.core.exceptions import MatchNotFound, TelMatchError
from app.database.models import User

router = Router(name="matches")


async def _delete_callback_message(callback: CallbackQuery) -> None:
    if isinstance(callback.message, Message):
        await safe_delete_message(callback.message)


async def send_matches_list(bot: Bot, chat_id: int, user: User, app: AppServices) -> None:
    matches = await app.matching_service.list_matches(user.id)
    if not matches:
        await bot.send_message(
            chat_id,
            "Belum ada match. Terus cari profil dan saling like untuk membuat match.",
            reply_markup=back_to_menu_keyboard(),
        )
        return
    lines = ["<b>Match Saya</b>", ""]
    buttons: list[tuple[int, str]] = []
    for index, match in enumerate(matches, start=1):
        name = match.other_profile.name
        lines.append(f"{index}. {escape(name, quote=False)}")
        buttons.append((match.match_id, name))
    lines.extend(["", "Kontak pribadi tidak dibagikan otomatis."])
    await bot.send_message(
        chat_id,
        "\n".join(lines),
        reply_markup=matches_keyboard(buttons),
    )


@router.callback_query(F.data == "menu:matches")
async def handle_matches_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    await callback.answer()
    await _delete_callback_message(callback)
    await send_matches_list(callback.bot, callback.from_user.id, user, app)


@router.callback_query(F.data.startswith("match:view:"))
async def handle_match_view(callback: CallbackQuery, user: User, app: AppServices) -> None:
    try:
        match_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        detail = await app.matching_service.get_match_detail(user.id, match_id)
    except MatchNotFound as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await _delete_callback_message(callback)
    heading = "<b>Profil Match</b>" if detail.status == "active" else "<b>Match Tidak Aktif</b>"
    await send_profile_photo(
        callback.bot,
        callback.from_user.id,
        detail.other_profile,
        caption=match_caption(detail.other_profile, heading=heading),
        reply_markup=match_detail_keyboard(match_id, status=detail.status),
    )


@router.callback_query(F.data.startswith("match:unmatch_ask:"))
async def handle_unmatch_ask(callback: CallbackQuery, user: User, app: AppServices) -> None:
    try:
        match_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        detail = await app.matching_service.get_match_detail(user.id, match_id)
    except MatchNotFound as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if detail.status != "active":
        await callback.answer("Match ini sudah tidak aktif.", show_alert=True)
        return
    await callback.answer()
    await _delete_callback_message(callback)
    await callback.bot.send_message(
        callback.from_user.id,
        f"Yakin ingin unmatch dengan {escape(detail.other_profile.name, quote=False)}?",
        reply_markup=unmatch_confirm_keyboard(match_id),
    )


@router.callback_query(F.data.startswith("match:unmatch:"))
async def handle_unmatch(callback: CallbackQuery, user: User, app: AppServices) -> None:
    try:
        match_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        await app.matching_service.unmatch(user.id, match_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("Match dihapus.")
    await _delete_callback_message(callback)
    await callback.bot.send_message(
        callback.from_user.id,
        "Match telah dihapus.",
        reply_markup=back_to_menu_keyboard(),
    )
