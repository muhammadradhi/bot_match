"""Discovery: browsing profiles, Love, Pass, Love + Note, block, and report."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.handlers.reports import report_category_prompt
from app.bot.keyboards.common import discovery_nav_keyboard
from app.bot.keyboards.discovery import (
    candidate_keyboard,
    love_note_input_keyboard,
    love_note_preview_keyboard,
    report_categories_keyboard,
)
from app.bot.states.registration import LoveNoteStates, MenuStates, ReportStates
from app.bot.utils.formatting import profile_caption
from app.bot.utils.notifications import (
    notify_incoming_like,
    notify_match,
    send_profile_photo,
)
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.exceptions import TelMatchError
from app.database.models import User

router = Router(name="discovery")


def _target_id_from_callback(callback: CallbackQuery, prefix: str) -> int | None:
    data = callback.data or ""
    if not data.startswith(prefix):
        return None
    try:
        return int(data[len(prefix) :])
    except ValueError:
        return None


async def send_next_candidate(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    *,
    state: FSMContext | None = None,
) -> None:
    if state is not None:
        await state.set_state(MenuStates.discover)
        await state.set_data({})
    try:
        candidate = await app.discovery_service.get_next_candidate(user.id)
    except TelMatchError as exc:
        await bot.send_message(
            chat_id,
            escape(str(exc)),
            reply_markup=discovery_nav_keyboard(),
        )
        return
    if candidate is None:
        await bot.send_message(
            chat_id,
            "Belum ada profil baru yang bisa ditampilkan saat ini. "
            "Coba lagi nanti atau ubah preferensi kamu.",
            reply_markup=discovery_nav_keyboard(),
        )
        return
    await send_profile_photo(
        bot,
        chat_id,
        candidate,
        caption=profile_caption(candidate),
        reply_markup=candidate_keyboard(candidate.user_id),
    )
    await bot.send_message(
        chat_id,
        "Gunakan tombol navigasi di bawah atau pilih aksi pada profil.",
        reply_markup=discovery_nav_keyboard(),
    )


async def _send_love_note_prompt(
    bot: Bot, chat_id: int, target_user_id: int
) -> None:
    await bot.send_message(
        chat_id,
        "<b>💌 Love + Note</b>\n\n"
        "Tulis pesan pembuka singkat (1-200 karakter) untuk profil ini. "
        "Pesan akan tersimpan bersama Love dan ditampilkan saat kalian saling Love.\n\n"
        "Kirim pesanmu sekarang atau tekan Batal.",
        reply_markup=love_note_input_keyboard(target_user_id),
    )


async def _send_love_note_preview(
    bot: Bot,
    chat_id: int,
    target_user_id: int,
    profile_name: str,
    note: str,
) -> None:
    await bot.send_message(
        chat_id,
        "<b>Pratinjau Love + Note</b>\n\n"
        f"Kepada: <b>{escape(profile_name)}</b>\n"
        f"Pesan: {escape(note)}\n\n"
        "Kirim Love + Note ini?",
        reply_markup=love_note_preview_keyboard(target_user_id),
    )


@router.callback_query(F.data == "menu:discover")
async def handle_discover_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await callback.answer("Username Telegram wajib diatur terlebih dahulu.", show_alert=True)
        await send_username_required(callback.bot, callback.from_user.id)
        return
    await callback.answer()
    await send_next_candidate(
        callback.bot, callback.from_user.id, user, app, state=state
    )


@router.callback_query(F.data.startswith("disc:like:"))
async def handle_like(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _target_id_from_callback(callback, "disc:like:")
    if target_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        result = await app.likes_service.like_user(user.id, target_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    if result.match_created and result.match_id is not None:
        await notify_match(callback.bot, app.matching_service, result.match_id)
        await callback.answer("💗 Kamu saling Love!")
        return
    if result.already_liked and result.match_status == "unmatched":
        await callback.answer("Profil ini sudah pernah match sebelumnya.")
    else:
        await callback.answer("💗 Love tersimpan.")
    if (
        result.new_like
        and result.like_id is not None
        and result.receiver_telegram_id is not None
    ):
        await notify_incoming_like(
            callback.bot, result.receiver_telegram_id, result.like_id
        )
    await send_next_candidate(
        callback.bot, callback.from_user.id, user, app, state=state
    )


@router.callback_query(F.data.startswith("disc:pass:"))
async def handle_pass(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _target_id_from_callback(callback, "disc:pass:")
    if target_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        await app.likes_service.pass_user(user.id, target_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("👎 Profil di-Pass.")
    await send_next_candidate(
        callback.bot, callback.from_user.id, user, app, state=state
    )


@router.callback_query(F.data.startswith("disc:lovenote:"))
async def handle_love_note_start(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    target_id = _target_id_from_callback(callback, "disc:lovenote:")
    if target_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    if target_id == user.id:
        await callback.answer(
            "Kamu tidak dapat mengirim Love + Note ke dirimu sendiri.", show_alert=True
        )
        return
    await state.clear()
    await state.set_state(LoveNoteStates.waiting_note)
    await state.set_data({"target_id": target_id})
    await callback.answer()
    await _send_love_note_prompt(callback.bot, callback.from_user.id, target_id)


@router.message(LoveNoteStates.waiting_note, F.text)
async def handle_love_note_text(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    data = await state.get_data()
    target_id = data.get("target_id")
    if not isinstance(target_id, int):
        await state.clear()
        await state.set_state(MenuStates.discover)
        await state.set_data({})
        await message.answer(
            "Sesi Love + Note tidak valid. Mulai lagi dari Cari Profil.",
            reply_markup=discovery_nav_keyboard(),
        )
        return
    raw_text = message.text or ""
    try:
        note = app.likes_service.validate_note(raw_text)
    except TelMatchError as exc:
        await message.answer(
            f"{escape(str(exc))}\n\nKirim pesan lain atau tekan Batal.",
            reply_markup=love_note_input_keyboard(target_id),
        )
        return
    if note is None:
        await _send_love_note_prompt(message.bot, message.chat.id, target_id)
        return
    profile = await app.profile_service.get_profile(target_id)
    if profile is None:
        await state.clear()
        await state.set_state(MenuStates.discover)
        await state.set_data({})
        await message.answer(
            "Profil tujuan tidak ditemukan.",
            reply_markup=discovery_nav_keyboard(),
        )
        return
    await state.update_data(note=note, profile_name=profile.name)
    await state.set_state(LoveNoteStates.confirm)
    await _send_love_note_preview(
        message.bot, message.chat.id, target_id, profile.name, note
    )


@router.message(LoveNoteStates.waiting_note)
async def handle_love_note_non_text(
    message: Message, state: FSMContext, app: AppServices
) -> None:
    data = await state.get_data()
    target_id = data.get("target_id")
    if not isinstance(target_id, int):
        await state.clear()
        await state.set_state(MenuStates.discover)
        await state.set_data({})
        await message.answer(
            "Sesi Love + Note tidak valid. Mulai lagi dari Cari Profil.",
            reply_markup=discovery_nav_keyboard(),
        )
        return
    await _send_love_note_prompt(message.bot, message.chat.id, target_id)


@router.callback_query(F.data.startswith("ln:edit:"))
async def handle_love_note_edit(
    callback: CallbackQuery, state: FSMContext, app: AppServices
) -> None:
    target_id = _target_id_from_callback(callback, "ln:edit:")
    data = await state.get_data()
    state_target = data.get("target_id")
    current_state = await state.get_state()
    if target_id is None or state_target != target_id or current_state not in {
        LoveNoteStates.waiting_note.state,
        LoveNoteStates.confirm.state,
    }:
        await callback.answer(
            "Sesi Love + Note tidak valid. Mulai lagi dari Cari Profil.", show_alert=True
        )
        return
    await state.set_state(LoveNoteStates.waiting_note)
    await state.set_data({"target_id": target_id})
    await callback.answer("Silakan tulis ulang pesanmu.")
    await _send_love_note_prompt(callback.bot, callback.from_user.id, target_id)


@router.callback_query(F.data.startswith("ln:cancel:"))
async def handle_love_note_cancel(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    await callback.answer("Love + Note dibatalkan.")
    await send_next_candidate(
        callback.bot, callback.from_user.id, user, app, state=state
    )


@router.callback_query(F.data.startswith("ln:send:"))
async def handle_love_note_send(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _target_id_from_callback(callback, "ln:send:")
    data = await state.get_data()
    state_target = data.get("target_id")
    note = data.get("note")
    current_state = await state.get_state()
    if (
        target_id is None
        or current_state != LoveNoteStates.confirm.state
        or state_target != target_id
        or not isinstance(note, str)
    ):
        await state.clear()
        await callback.answer(
            "Sesi Love + Note tidak valid. Mulai lagi dari Cari Profil.", show_alert=True
        )
        return
    await state.clear()
    try:
        result = await app.likes_service.like_user(user.id, target_id, note=note)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await callback.answer("💌 Love + Note terkirim.")
    if result.match_created and result.match_id is not None:
        await notify_match(callback.bot, app.matching_service, result.match_id)
        return
    if result.already_liked and result.match_status == "unmatched":
        await callback.answer("Profil ini sudah pernah match sebelumnya.")
    else:
        pass
    if (
        result.new_like
        and result.like_id is not None
        and result.receiver_telegram_id is not None
    ):
        await notify_incoming_like(
            callback.bot, result.receiver_telegram_id, result.like_id
        )
    await send_next_candidate(
        callback.bot, callback.from_user.id, user, app, state=None
    )


@router.message(LoveNoteStates.confirm)
async def handle_love_note_confirm_reminder(
    message: Message, state: FSMContext, app: AppServices
) -> None:
    data = await state.get_data()
    target_id = data.get("target_id")
    note = data.get("note")
    profile_name = data.get("profile_name")
    if (
        not isinstance(target_id, int)
        or not isinstance(note, str)
        or not isinstance(profile_name, str)
    ):
        await state.clear()
        await state.set_state(MenuStates.discover)
        await state.set_data({})
        await message.answer(
            "Sesi Love + Note tidak valid. Mulai lagi dari Cari Profil.",
            reply_markup=discovery_nav_keyboard(),
        )
        return
    await _send_love_note_preview(
        message.bot, message.chat.id, target_id, profile_name, note
    )


@router.callback_query(F.data.startswith("disc:block:"))
async def handle_block(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _target_id_from_callback(callback, "disc:block:")
    if target_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        await app.moderation_service.block_user(user.id, target_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("Pengguna telah diblokir.", show_alert=True)
    await send_next_candidate(
        callback.bot, callback.from_user.id, user, app, state=state
    )


@router.callback_query(F.data.startswith("disc:report:"))
async def handle_report_start(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _target_id_from_callback(callback, "disc:report:")
    if target_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    if target_id == user.id:
        await callback.answer("Kamu tidak dapat melaporkan diri sendiri.", show_alert=True)
        return
    await state.set_state(ReportStates.waiting_category)
    await state.set_data({"target_id": target_id})
    await callback.answer()
    await callback.bot.send_message(
        callback.from_user.id,
        report_category_prompt(),
        reply_markup=report_categories_keyboard(target_id),
    )
