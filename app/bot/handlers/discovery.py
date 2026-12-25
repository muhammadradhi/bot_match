"""Discovery: browsing profiles, Love, Pass, Love + Note, block, and report."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.handlers.reports import report_category_prompt
from app.bot.keyboards.discovery import (
    discovery_actions_keyboard,
    discovery_empty_keyboard,
    discovery_options_keyboard,
    love_note_input_keyboard,
    love_note_preview_keyboard,
    report_categories_keyboard,
)
from app.bot.states.registration import LoveNoteStates, MenuStates, ReportStates
from app.bot.utils.formatting import profile_caption
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.notifications import (
    notify_incoming_like,
    notify_match,
    send_profile_photo,
)
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import (
    DISCOVERY_BACK_LABEL,
    DISCOVERY_BLOCK_LABEL,
    DISCOVERY_FILTER_EMPTY_LABEL,
    DISCOVERY_FILTER_LABEL,
    DISCOVERY_HOME_LABEL,
    DISCOVERY_LOVE_LABEL,
    DISCOVERY_NOTE_LABEL,
    DISCOVERY_OPTIONS_LABEL,
    DISCOVERY_PASS_LABEL,
    DISCOVERY_REPORT_LABEL,
    LOVE_NOTE_EDIT_LABEL,
    LOVE_NOTE_SEND_LABEL,
    WIZARD_CANCEL_LABEL,
)
from app.core.exceptions import TelMatchError
from app.database.models import User
from app.modules.profiles.schemas import ProfileInfo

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
    state: FSMContext,
) -> None:
    await state.set_state(MenuStates.discover)
    await state.set_data({})
    try:
        candidate = await app.discovery_service.get_next_candidate(user.id)
    except TelMatchError as exc:
        await bot.send_message(
            chat_id,
            escape(str(exc)),
            reply_markup=discovery_empty_keyboard(),
        )
        return
    if candidate is None:
        await bot.send_message(
            chat_id,
            "Belum ada profil baru yang bisa ditampilkan saat ini. "
            "Coba lagi nanti atau ubah preferensi kamu.",
            reply_markup=discovery_empty_keyboard(),
        )
        return
    await state.set_data({"candidate_user_id": candidate.user_id})
    await send_profile_photo(
        bot,
        chat_id,
        candidate,
        caption=profile_caption(candidate),
        reply_markup=discovery_actions_keyboard(),
    )


def _candidate_id_from_data(data: dict) -> int | None:
    value = data.get("candidate_user_id")
    return value if isinstance(value, int) else None


async def _render_candidate(
    bot: Bot,
    chat_id: int,
    target_id: int,
    app: AppServices,
    state: FSMContext,
) -> None:
    profile = await app.profile_service.get_profile(target_id)
    if profile is None:
        raise TelMatchError("Profil ini sudah tidak tersedia.")
    await state.set_state(MenuStates.discover)
    await state.set_data({"candidate_user_id": target_id})
    await send_profile_photo(
        bot,
        chat_id,
        ProfileInfo.from_profile(profile),
        caption=profile_caption(ProfileInfo.from_profile(profile)),
        reply_markup=discovery_actions_keyboard(),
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


async def _perform_like(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    state: FSMContext,
    target_id: int,
) -> tuple[str, str]:
    try:
        result = await app.likes_service.like_user(user.id, target_id)
    except TelMatchError as exc:
        return "error", str(exc)
    if result.match_created and result.match_id is not None:
        await notify_match(bot, app.matching_service, result.match_id)
        return "match", "💗 Kamu saling Love!"
    if result.already_liked and result.match_status == "unmatched":
        status, text = "already_unmatched", "Profil ini sudah pernah match sebelumnya."
    else:
        status, text = "liked", "💗 Love tersimpan."
    if (
        result.new_like
        and result.like_id is not None
        and result.receiver_telegram_id is not None
    ):
        await notify_incoming_like(bot, result.receiver_telegram_id, result.like_id)
    return status, text


async def _perform_pass(
    user: User,
    app: AppServices,
    state: FSMContext,
    bot: Bot,
    chat_id: int,
    target_id: int,
) -> str | None:
    try:
        await app.likes_service.pass_user(user.id, target_id)
    except TelMatchError as exc:
        return str(exc)
    await send_next_candidate(bot, chat_id, user, app, state=state)
    return None


async def _perform_block(
    user: User,
    app: AppServices,
    state: FSMContext,
    bot: Bot,
    chat_id: int,
    target_id: int,
) -> str | None:
    try:
        await app.moderation_service.block_user(user.id, target_id)
    except TelMatchError as exc:
        return str(exc)
    await send_next_candidate(bot, chat_id, user, app, state=state)
    return None


async def _start_report(
    bot: Bot,
    chat_id: int,
    user: User,
    target_id: int,
    state: FSMContext,
) -> str | None:
    if target_id == user.id:
        return "Kamu tidak dapat melaporkan diri sendiri."
    await state.set_state(ReportStates.waiting_category)
    await state.set_data({"target_id": target_id})
    await bot.send_message(
        chat_id,
        report_category_prompt(),
        reply_markup=report_categories_keyboard(target_id),
    )
    return None


async def _cancel_love_note(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    await send_next_candidate(bot, chat_id, user, app, state=state)


async def _send_love_note_from_state(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    user: User,
    app: AppServices,
    *,
    expected_target: int | None = None,
) -> tuple[str, str]:
    data = await state.get_data()
    state_target = data.get("target_id")
    note = data.get("note")
    current_state = await state.get_state()
    if (
        current_state != LoveNoteStates.confirm.state
        or not isinstance(state_target, int)
        or not isinstance(note, str)
        or (expected_target is not None and state_target != expected_target)
    ):
        await state.clear()
        return (
            "invalid",
            "Sesi Love + Note tidak valid. Mulai lagi dari Cari Profil.",
        )
    await state.clear()
    try:
        result = await app.likes_service.like_user(user.id, state_target, note=note)
    except TelMatchError as exc:
        return "error", str(exc)
    if result.match_created and result.match_id is not None:
        await notify_match(bot, app.matching_service, result.match_id)
        return "match", "💗 Kamu saling Love!"
    if result.already_liked and result.match_status == "unmatched":
        status, text = "already_unmatched", "Profil ini sudah pernah match sebelumnya."
    else:
        status, text = "sent", "💌 Love + Note terkirim."
    if (
        result.new_like
        and result.like_id is not None
        and result.receiver_telegram_id is not None
    ):
        await notify_incoming_like(bot, result.receiver_telegram_id, result.like_id)
    return status, text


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
    status, text = await _perform_like(
        callback.bot, callback.from_user.id, user, app, state, target_id
    )
    if status == "error":
        await callback.answer(text, show_alert=True)
        return
    await callback.answer(text)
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
    error = await _perform_pass(
        user, app, state, callback.bot, callback.from_user.id, target_id
    )
    if error is not None:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer("👎 Profil di-Pass.")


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
            reply_markup=discovery_empty_keyboard(),
        )
        return
    if (message.text or "").strip() == WIZARD_CANCEL_LABEL:
        await _cancel_love_note(
            message.bot, message.chat.id, state, user, app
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
            reply_markup=discovery_empty_keyboard(),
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
            reply_markup=discovery_empty_keyboard(),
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
    await callback.answer("Love + Note dibatalkan.")
    await _cancel_love_note(
        callback.bot, callback.from_user.id, state, user, app
    )


@router.callback_query(F.data.startswith("ln:send:"))
async def handle_love_note_send(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _target_id_from_callback(callback, "ln:send:")
    if target_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    status, text = await _send_love_note_from_state(
        callback.bot,
        callback.from_user.id,
        state,
        user,
        app,
        expected_target=target_id,
    )
    if status in {"invalid", "error"}:
        await callback.answer(text, show_alert=True)
        return
    await callback.answer(text)
    await send_next_candidate(
        callback.bot, callback.from_user.id, user, app, state=state
    )


@router.message(LoveNoteStates.confirm, F.text == LOVE_NOTE_SEND_LABEL)
async def handle_love_note_send_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    status, text = await _send_love_note_from_state(
        message.bot, message.chat.id, state, user, app
    )
    if status in {"invalid", "error"}:
        await message.answer(text, reply_markup=discovery_empty_keyboard())
        return
    await message.answer(text)
    await send_next_candidate(
        message.bot, message.chat.id, user, app, state=state
    )


@router.message(LoveNoteStates.confirm, F.text == LOVE_NOTE_EDIT_LABEL)
async def handle_love_note_edit_label(
    message: Message,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    target_id = data.get("target_id")
    if not isinstance(target_id, int):
        await state.clear()
        await message.answer(
            "Sesi Love + Note tidak valid. Mulai lagi dari Cari Profil.",
            reply_markup=discovery_empty_keyboard(),
        )
        return
    await state.set_state(LoveNoteStates.waiting_note)
    await state.set_data({"target_id": target_id})
    await _send_love_note_prompt(message.bot, message.chat.id, target_id)


@router.message(LoveNoteStates.confirm, F.text == WIZARD_CANCEL_LABEL)
async def handle_love_note_cancel_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await _cancel_love_note(message.bot, message.chat.id, state, user, app)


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
            reply_markup=discovery_empty_keyboard(),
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
    error = await _perform_block(
        user, app, state, callback.bot, callback.from_user.id, target_id
    )
    if error is not None:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer("Pengguna telah diblokir.", show_alert=True)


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
    error = await _start_report(
        callback.bot, callback.from_user.id, user, target_id, state
    )
    if error is not None:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer()


@router.message(MenuStates.discover, F.text == DISCOVERY_LOVE_LABEL)
async def handle_discovery_love(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _candidate_id_from_data(await state.get_data())
    if target_id is None:
        await message.answer(
            "Profil sudah tidak tersedia. Memuat profil berikutnya.",
            reply_markup=discovery_empty_keyboard(),
        )
        await send_next_candidate(message.bot, message.chat.id, user, app, state=state)
        return
    status, text = await _perform_like(
        message.bot, message.chat.id, user, app, state, target_id
    )
    if status == "error":
        await message.answer(text)
        return
    if status == "match":
        await message.answer(text)
    elif status == "already_unmatched":
        await message.answer(text)
    await send_next_candidate(
        message.bot, message.chat.id, user, app, state=state
    )


@router.message(MenuStates.discover, F.text == DISCOVERY_PASS_LABEL)
async def handle_discovery_pass(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _candidate_id_from_data(await state.get_data())
    if target_id is None:
        await send_next_candidate(message.bot, message.chat.id, user, app, state=state)
        return
    error = await _perform_pass(
        user, app, state, message.bot, message.chat.id, target_id
    )
    if error is not None:
        await message.answer(error)


@router.message(MenuStates.discover, F.text == DISCOVERY_NOTE_LABEL)
async def handle_discovery_note(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _candidate_id_from_data(await state.get_data())
    if target_id is None:
        await message.answer(
            "Profil sudah tidak tersedia. Memuat profil berikutnya.",
            reply_markup=discovery_empty_keyboard(),
        )
        await send_next_candidate(message.bot, message.chat.id, user, app, state=state)
        return
    if target_id == user.id:
        await message.answer("Kamu tidak dapat mengirim Love + Note ke dirimu sendiri.")
        return
    await state.set_state(LoveNoteStates.waiting_note)
    await state.set_data({"target_id": target_id})
    await _send_love_note_prompt(message.bot, message.chat.id, target_id)


@router.message(MenuStates.discover, F.text == DISCOVERY_OPTIONS_LABEL)
async def handle_discovery_options(
    message: Message,
    state: FSMContext,
) -> None:
    if _candidate_id_from_data(await state.get_data()) is None:
        await message.answer(
            "Pilih Cari Profil untuk melihat profil berikutnya.",
            reply_markup=discovery_empty_keyboard(),
        )
        return
    await message.answer(
        "Pilih opsi untuk profil ini:",
        reply_markup=discovery_options_keyboard(),
    )


@router.message(MenuStates.discover, F.text == DISCOVERY_HOME_LABEL)
async def handle_discovery_home(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(MenuStates.discover, F.text == DISCOVERY_BLOCK_LABEL)
async def handle_discovery_block(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _candidate_id_from_data(await state.get_data())
    if target_id is None:
        await send_next_candidate(message.bot, message.chat.id, user, app, state=state)
        return
    error = await _perform_block(
        user, app, state, message.bot, message.chat.id, target_id
    )
    if error is not None:
        await message.answer(error)
        return
    await message.answer("Pengguna telah diblokir.")


@router.message(MenuStates.discover, F.text == DISCOVERY_REPORT_LABEL)
async def handle_discovery_report(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _candidate_id_from_data(await state.get_data())
    if target_id is None:
        await send_next_candidate(message.bot, message.chat.id, user, app, state=state)
        return
    error = await _start_report(
        message.bot, message.chat.id, user, target_id, state
    )
    if error is not None:
        await message.answer(error)


@router.message(MenuStates.discover, F.text.in_({
    DISCOVERY_FILTER_LABEL,
    DISCOVERY_FILTER_EMPTY_LABEL,
}))
async def handle_discovery_filter(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    from app.bot.handlers.filters import send_filters_summary

    await send_filters_summary(message.bot, message.chat.id, user, app, state=state)


@router.message(MenuStates.discover, F.text == DISCOVERY_BACK_LABEL)
async def handle_discovery_back(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    target_id = _candidate_id_from_data(await state.get_data())
    if target_id is None:
        await send_next_candidate(message.bot, message.chat.id, user, app, state=state)
        return
    try:
        await _render_candidate(
            message.bot, message.chat.id, target_id, app, state
        )
    except TelMatchError as exc:
        await message.answer(escape(str(exc)))
        await send_next_candidate(message.bot, message.chat.id, user, app, state=state)
