"""Match list, detail, unmatch, and block handlers."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.handlers.discovery import send_next_candidate
from app.bot.keyboards.common import (
    back_to_menu_keyboard,
    match_detail_nav_keyboard,
    next_actions_keyboard,
)
from app.bot.keyboards.discovery import (
    match_block_confirm_keyboard,
    match_detail_keyboard,
    matches_keyboard,
    unmatch_confirm_keyboard,
)
from app.bot.states.registration import MenuStates
from app.bot.utils.formatting import match_caption
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.notifications import send_profile_photo
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import (
    BACK_TO_LIST_LABEL,
    MAIN_MENU_LABEL,
    NAV_DISCOVER_LABEL,
    NAV_LIKES_LABEL,
)
from app.core.exceptions import MatchNotFound, TelMatchError
from app.database.models import User

router = Router(name="matches")


async def send_matches_list(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    *,
    state: FSMContext,
) -> None:
    try:
        matches = await app.matching_service.list_matches(user.id)
    except TelMatchError as exc:
        await state.clear()
        await bot.send_message(
            chat_id, escape(str(exc), quote=False), reply_markup=back_to_menu_keyboard()
        )
        return
    if not matches:
        await state.set_state(MenuStates.matches)
        await state.set_data({"match_ids": []})
        await bot.send_message(
            chat_id,
            "Belum ada match. Tekan Cari Profil, lalu kirim Love atau Love + Note "
            "agar bisa saling match.",
            reply_markup=next_actions_keyboard(),
        )
        return
    lines = [
        "<b>Match Saya</b>",
        "",
        "Pilih nomor match di bawah untuk melihat profil dan detail percakapan.",
    ]
    buttons: list[tuple[int, str]] = []
    for index, match in enumerate(matches, start=1):
        name = match.other_profile.name
        lines.append(f"{index}. {escape(name, quote=False)}")
        buttons.append((match.match_id, name))
    lines.extend(
        [
            "",
            "Username Telegram ditampilkan otomatis selama match aktif. "
            "Unmatch mengakhiri match; Blokir mencegah interaksi di masa depan.",
        ]
    )
    await state.set_state(MenuStates.matches)
    await state.set_data(
        {"match_ids": [match.match_id for match in matches]}
    )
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
    if not has_valid_username(user.telegram_username):
        await callback.answer("Username Telegram wajib diatur terlebih dahulu.", show_alert=True)
        await send_username_required(callback.bot, callback.from_user.id)
        return
    await callback.answer()
    await send_matches_list(
        callback.bot, callback.from_user.id, user, app, state=state
    )


@router.message(MenuStates.matches, F.text == MAIN_MENU_LABEL)
async def handle_matches_main_menu(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await send_main_menu(
        message.bot, message.chat.id, app, user, state=state
    )


@router.message(MenuStates.matches, F.text.regexp(r"^\d+$"))
async def handle_matches_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    data = await state.get_data()
    match_ids = data.get("match_ids", [])
    try:
        number = int((message.text or "").strip())
    except ValueError:
        return
    if not isinstance(match_ids, list) or not 1 <= number <= len(match_ids):
        await message.answer(
            "Pilihan tidak dikenal. Ketik nomor match yang tersedia atau tekan tombol menu."
        )
        return
    match_id = match_ids[number - 1]
    found = await send_match_detail(
        message.bot, message.chat.id, user, match_id, app, state=state
    )
    if not found:
        await message.answer("Match tidak ditemukan.")


@router.message(MenuStates.matches, F.text == NAV_DISCOVER_LABEL)
async def handle_matches_discover_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    await send_next_candidate(message.bot, message.chat.id, user, app, state=state)


@router.message(MenuStates.matches, F.text == NAV_LIKES_LABEL)
async def handle_matches_likes_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    from app.bot.handlers.likes import send_incoming_likes_list

    await send_incoming_likes_list(
        message.bot, message.chat.id, user, app, state=state
    )


def _contact_note(detail) -> str:
    lines: list[str] = []
    if detail.status != "active":
        lines.append("Match sudah tidak aktif. Kontak tidak lagi ditampilkan.")
    elif detail.chat_url and detail.other_username:
        username = escape(detail.other_username, quote=False)
        lines.append(
            f"Username Telegram: @{username}\n"
            "Kamu bisa membuka chat lewat tombol di bawah."
        )
    else:
        lines.append(
            "Pasangan belum memiliki username Telegram. Kamu tetap bisa melihat "
            "profil dan mengelola match ini."
        )
    if detail.status == "active" and detail.incoming_note:
        lines.append(f"💌 Pesan dari pasangan: {escape(detail.incoming_note, quote=False)}")
    return "\n".join(lines)


async def send_match_detail(
    bot: Bot,
    chat_id: int,
    user: User,
    match_id: int,
    app: AppServices,
    *,
    state: FSMContext,
) -> bool:
    try:
        detail = await app.matching_service.get_match_detail(user.id, match_id)
    except MatchNotFound:
        return False
    await state.set_state(MenuStates.match_detail)
    await state.set_data({"match_id": match_id})
    heading = "<b>Profil Match</b>" if detail.status == "active" else "<b>Match Tidak Aktif</b>"
    await send_profile_photo(
        bot,
        chat_id,
        detail.other_profile,
        caption=match_caption(
            detail.other_profile,
            heading=heading,
            contact_note=_contact_note(detail),
        ),
        reply_markup=match_detail_keyboard(
            match_id,
            status=detail.status,
            chat_url=detail.chat_url,
            other_username=detail.other_username,
        ),
    )
    await bot.send_message(
        chat_id,
        "Gunakan tombol di bawah untuk kembali ke daftar match atau menu utama.",
        reply_markup=match_detail_nav_keyboard(),
    )
    return True


@router.message(MenuStates.match_detail, F.text == BACK_TO_LIST_LABEL)
async def handle_match_detail_back(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await send_matches_list(message.bot, message.chat.id, user, app, state=state)


@router.callback_query(F.data.startswith("match:view:"))
async def handle_match_view(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    try:
        match_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    found = await send_match_detail(
        callback.bot,
        callback.from_user.id,
        user,
        match_id,
        app,
        state=state,
    )
    if not found:
        await callback.answer("Match tidak ditemukan.", show_alert=True)
        return
    await callback.answer()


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
    name = escape(detail.other_profile.name, quote=False)
    await callback.answer()
    await callback.bot.send_message(
        callback.from_user.id,
        f"Yakin ingin Unmatch dengan {name}?\n\n"
        "Unmatch hanya mengakhiri match ini dan menyembunyikan kontak. "
        "Jika kamu juga ingin mencegah interaksi di masa depan, pilih Blokir.",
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
    await callback.answer("Match diakhiri (Unmatch).")
    await callback.bot.send_message(
        callback.from_user.id,
        "Match telah diakhiri. Kontak pasangan tidak lagi ditampilkan.",
        reply_markup=next_actions_keyboard(),
    )


@router.callback_query(F.data.startswith("match:block_ask:"))
async def handle_match_block_ask(callback: CallbackQuery, user: User, app: AppServices) -> None:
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
    name = escape(detail.other_profile.name, quote=False)
    await callback.answer()
    await callback.bot.send_message(
        callback.from_user.id,
        f"Yakin ingin memblokir {name}?\n\n"
        "Memblokir akan mengakhiri match dan mencegah interaksi di masa depan. "
        "Jika kamu hanya ingin mengakhiri match ini, gunakan Unmatch.",
        reply_markup=match_block_confirm_keyboard(match_id),
    )


@router.callback_query(F.data.startswith("match:block:"))
async def handle_match_block(callback: CallbackQuery, user: User, app: AppServices) -> None:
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
    try:
        await app.moderation_service.block_user(user.id, detail.other_user_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("Pengguna diblokir.")
    await callback.bot.send_message(
        callback.from_user.id,
        "Pengguna telah diblokir. Match diakhiri dan interaksi di masa depan dicegah.",
        reply_markup=next_actions_keyboard(),
    )
