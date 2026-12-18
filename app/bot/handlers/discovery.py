"""Discovery: browsing profiles, like, pass, block, and report entry points."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.keyboards.discovery import candidate_keyboard, report_categories_keyboard
from app.bot.utils.formatting import profile_caption
from app.bot.utils.notifications import notify_match, safe_delete_message, send_profile_photo
from app.core.exceptions import TelMatchError
from app.database.models import User

router = Router(name="discovery")


async def _delete_callback_message(callback: CallbackQuery) -> None:
    if isinstance(callback.message, Message):
        await safe_delete_message(callback.message)


async def send_next_candidate(bot: Bot, chat_id: int, user: User, app: AppServices) -> None:
    try:
        candidate = await app.discovery_service.get_next_candidate(user.id)
    except TelMatchError as exc:
        await bot.send_message(chat_id, str(exc))
        return
    if candidate is None:
        await bot.send_message(
            chat_id,
            "Belum ada profil baru yang bisa ditampilkan saat ini. "
            "Coba lagi nanti atau ubah preferensi kamu.",
        )
        return
    await send_profile_photo(
        bot,
        chat_id,
        candidate,
        caption=profile_caption(candidate),
        reply_markup=candidate_keyboard(candidate.user_id),
    )


@router.callback_query(F.data == "menu:discover")
async def handle_discover_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    await callback.answer()
    await _delete_callback_message(callback)
    await send_next_candidate(callback.bot, callback.from_user.id, user, app)


@router.callback_query(F.data.startswith("disc:like:"))
async def handle_like(callback: CallbackQuery, user: User, app: AppServices) -> None:
    try:
        target_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        result = await app.likes_service.like_user(user.id, target_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await _delete_callback_message(callback)
    if result.match_created and result.match_id is not None:
        await notify_match(callback.bot, app.matching_service, result.match_id)
        await callback.answer("Kamu saling menyukai!")
        return
    if result.already_liked and result.match_status == "unmatched":
        await callback.answer("Profil ini sudah pernah match sebelumnya.")
    else:
        await callback.answer("Like tersimpan.")
    await send_next_candidate(callback.bot, callback.from_user.id, user, app)


@router.callback_query(F.data.startswith("disc:pass:"))
async def handle_pass(callback: CallbackQuery, user: User, app: AppServices) -> None:
    try:
        target_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        await app.likes_service.pass_user(user.id, target_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("Profil dilewati.")
    await _delete_callback_message(callback)
    await send_next_candidate(callback.bot, callback.from_user.id, user, app)


@router.callback_query(F.data.startswith("disc:block:"))
async def handle_block(callback: CallbackQuery, user: User, app: AppServices) -> None:
    try:
        target_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        await app.moderation_service.block_user(user.id, target_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("Pengguna telah diblokir.", show_alert=True)
    await _delete_callback_message(callback)
    await send_next_candidate(callback.bot, callback.from_user.id, user, app)


@router.callback_query(F.data.startswith("disc:report:"))
async def handle_report_start(callback: CallbackQuery, user: User, app: AppServices) -> None:
    try:
        target_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    if target_id == user.id:
        await callback.answer("Kamu tidak dapat melaporkan diri sendiri.", show_alert=True)
        return
    await callback.answer()
    await _delete_callback_message(callback)
    await callback.bot.send_message(
        callback.from_user.id,
        "Pilih alasan laporan:",
        reply_markup=report_categories_keyboard(target_id),
    )
