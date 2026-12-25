"""Campus Outfit review queue for the Admin Bot."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from app.admin_bot.formatting import (
    format_datetime,
    verification_detail_text,
)
from app.admin_bot.keyboards import (
    admin_reply_keyboard,
    cancel_keyboard,
    verification_detail_keyboard,
    verification_list_keyboard,
)
from app.admin_bot.navigation import (
    hide_reply_keyboard,
    replace_callback_screen,
    send_screen,
)
from app.admin_bot.states import AdminMenuStates, AdminVerificationStates
from app.bot.container import AppServices
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.notifications import safe_delete_message, send_user_notification
from app.bot.utils.profile_flow import send_onboarding_photo_prompt
from app.core.constants import (
    CAMPUS_OUTFIT_REJECTION_REASON_MAX_LENGTH,
    VerificationStatus,
)
from app.core.exceptions import TelMatchError
from app.core.logging import get_logger
from app.modules.verification.schemas import PendingCampusOutfitReview

logger = get_logger(__name__)

router = Router(name="admin_verification")

_PAGE_SIZE = 5


async def _set_main(state: FSMContext) -> None:
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})


def _parse_part(value: str) -> int | None:
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed >= 0 else None


def _parse_id(value: str) -> int | None:
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed > 0 else None


def _queue_text(
    items: list[PendingCampusOutfitReview], *, page: int, total: int
) -> str:
    lines = ["<b>Antrean Verifikasi Campus Outfit</b>", ""]
    if not items:
        lines.append("Tidak ada pengajuan yang menunggu peninjauan.")
    else:
        for item in items:
            lines.append(
                f"• <b>#{item.verification_id}</b> — Telegram ID <code>{item.telegram_id}</code>"
            )
            lines.append(f"  Diajukan: {format_datetime(item.submitted_at)}")
    lines.extend(["", f"Halaman {page + 1} • Total menunggu: {total}"])
    return "\n".join(lines)


async def send_verification_queue_screen(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    admin_telegram_id: int,
    page: int = 0,
) -> None:
    text, keyboard = await _queue_payload(app, admin_telegram_id, page)
    await send_screen(bot, chat_id, text, keyboard)


async def _queue_payload(
    app: AppServices, admin_telegram_id: int, page: int
) -> tuple[str, object]:
    total = await app.admin_service.count_pending_campus_outfit(admin_telegram_id)
    if total <= 0:
        page = 0
        items: list[PendingCampusOutfitReview] = []
    else:
        last_page = (total - 1) // _PAGE_SIZE
        page = min(page, last_page)
        items = await app.admin_service.list_pending_campus_outfit(
            admin_telegram_id, limit=_PAGE_SIZE, offset=page * _PAGE_SIZE
        )
    has_next = page * _PAGE_SIZE + len(items) < total
    keyboard = verification_list_keyboard(
        items, page=page, has_prev=page > 0, has_next=has_next
    )
    return _queue_text(items, page=page, total=total), keyboard


def _approval_notification() -> str:
    return (
        "Verifikasi Campus Outfit kamu <b>disetujui</b>.\n"
        "Kamu sekarang dapat menggunakan TelMatch."
    )


def _rejection_notification(reason: str | None) -> str:
    lines = ["Verifikasi Campus Outfit kamu <b>ditolak</b>."]
    if reason:
        lines.append(f"Alasan: {escape(reason, quote=False)}")
    lines.append(
        "Kamu dapat mengajukan ulang melalui menu verifikasi di Public Bot."
    )
    return "\n".join(lines)


@router.callback_query(F.data.startswith("adm:vfy:list:"))
async def handle_verification_list(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    page = _parse_part((callback.data or "").split(":", 3)[3])
    if page is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    previous_state = await state.get_state()
    await _set_main(state)
    if previous_state == AdminVerificationStates.waiting_rejection_reason.state:
        await send_screen(
            callback.bot,
            callback.from_user.id,
            "Penolakan dibatalkan.",
            admin_reply_keyboard(),
        )
    try:
        text, keyboard = await _queue_payload(app, admin_telegram_id, page)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await replace_callback_screen(callback, text, keyboard)


@router.callback_query(F.data.startswith("adm:vfy:view:"))
async def handle_verification_view(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 5:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    page = _parse_part(parts[3])
    verification_id = _parse_id(parts[4])
    if page is None or verification_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    await _set_main(state)
    try:
        detail = await app.admin_service.get_campus_outfit_detail(
            admin_telegram_id, verification_id
        )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    text = verification_detail_text(detail)
    keyboard = verification_detail_keyboard(verification_id, page=page)
    await callback.answer()

    if (
        detail.status == VerificationStatus.PENDING_REVIEW.value
        and detail.has_evidence
    ):
        try:
            evidence = await app.admin_service.load_campus_outfit_evidence(
                admin_telegram_id, verification_id
            )
        except TelMatchError:
            evidence = None
            text += (
                "\n\n<b>Bukti foto gagal dimuat.</b> "
                "Jangan putuskan pengajuan sebelum bukti dapat diperiksa."
            )
        if evidence is not None:
            # Previous evidence photo is a security-sensitive exception and may
            # be removed; ordinary navigation messages are never deleted.
            if isinstance(callback.message, Message) and callback.message.photo:
                await safe_delete_message(callback.message)
            try:
                await callback.bot.send_photo(
                    chat_id=callback.from_user.id,
                    photo=BufferedInputFile(evidence, filename="campus-outfit.jpg"),
                    caption=text,
                    reply_markup=keyboard,
                )
                return
            except TelegramAPIError as exc:
                logger.warning(
                    "admin_evidence_send_failed",
                    extra={
                        "verification_id": verification_id,
                        "error_type": type(exc).__name__,
                    },
                )
                text += (
                    "\n\n<b>Bukti foto gagal dikirim.</b> "
                    "Jangan putuskan pengajuan sebelum bukti dapat diperiksa."
                )
    await replace_callback_screen(callback, text, keyboard)


@router.callback_query(F.data.startswith("adm:vfy:ok:"))
async def handle_verification_approve(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 5:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    verification_id = _parse_id(parts[3])
    page = _parse_part(parts[4])
    if verification_id is None or page is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        result = await app.admin_service.decide_campus_outfit(
            admin_telegram_id, verification_id, approve=True
        )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await _set_main(state)
    await callback.answer("Pengajuan disetujui.")
    if isinstance(callback.message, Message) and callback.message.photo:
        await safe_delete_message(callback.message)
    await send_user_notification(
        notifier_bot,
        result.telegram_id,
        _approval_notification(),
    )

    # Route the user to the appropriate next step after approval. The Admin Bot
    # runs in a separate process from the Public Bot, so it cannot set the
    # user's Public Bot FSM state. It only sends the next prompt; the Public
    # Bot resumes onboarding when the user responds (photo or /start).
    profile = await app.profile_service.get_profile(result.user_id)
    if profile is not None:
        user = await app.auth_service.get_user_by_id(result.user_id)
        if user is not None:
            await send_main_menu(
                notifier_bot, result.telegram_id, app, user
            )
    else:
        await send_onboarding_photo_prompt(notifier_bot, result.telegram_id, app)

    try:
        text, keyboard = await _queue_payload(app, admin_telegram_id, page)
    except TelMatchError:
        logger.exception("admin_queue_reload_failed")
        await callback.bot.send_message(
            callback.from_user.id,
            "Keputusan disimpan, tetapi antrean gagal dimuat ulang.",
            reply_markup=admin_reply_keyboard(),
        )
        return
    await replace_callback_screen(callback, text, keyboard)


@router.callback_query(F.data.startswith("adm:vfy:no:"))
async def handle_verification_reject_prompt(
    callback: CallbackQuery,
    state: FSMContext,
    admin_telegram_id: int,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 5:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    verification_id = _parse_id(parts[3])
    page = _parse_part(parts[4])
    if verification_id is None or page is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    await state.set_state(AdminVerificationStates.waiting_rejection_reason)
    await state.update_data(verification_id=verification_id, page=page)
    await callback.answer()
    await hide_reply_keyboard(callback.bot, callback.from_user.id)
    if isinstance(callback.message, Message) and callback.message.photo:
        await safe_delete_message(callback.message)
    await replace_callback_screen(
        callback,
        "Kirim alasan penolakan sebagai pesan teks (maksimal "
        f"{CAMPUS_OUTFIT_REJECTION_REASON_MAX_LENGTH} karakter), "
        "atau tekan Batal.",
        cancel_keyboard(f"adm:vfy:list:{page}"),
    )


@router.message(AdminVerificationStates.waiting_rejection_reason, F.text)
async def handle_rejection_reason(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
) -> None:
    data = await state.get_data()
    verification_id = data.get("verification_id")
    page = data.get("page", 0)
    if not isinstance(verification_id, int) or not isinstance(page, int):
        await _set_main(state)
        await message.answer(
            "Sesi penolakan tidak valid.", reply_markup=admin_reply_keyboard()
        )
        return
    reason = (message.text or "").strip()
    if reason.startswith("/"):
        await message.answer(
            "Kirim alasan penolakan sebagai teks, atau tekan Batal.",
            reply_markup=cancel_keyboard(f"adm:vfy:list:{page}"),
        )
        return
    if len(reason) > CAMPUS_OUTFIT_REJECTION_REASON_MAX_LENGTH:
        await message.answer(
            "Alasan penolakan maksimal "
            f"{CAMPUS_OUTFIT_REJECTION_REASON_MAX_LENGTH} karakter.",
            reply_markup=cancel_keyboard(f"adm:vfy:list:{page}"),
        )
        return
    try:
        result = await app.admin_service.decide_campus_outfit(
            admin_telegram_id,
            verification_id,
            approve=False,
            reason=reason or None,
        )
    except TelMatchError as exc:
        await _set_main(state)
        await message.answer(
            escape(str(exc), quote=False), reply_markup=admin_reply_keyboard()
        )
        return

    await _set_main(state)
    await send_user_notification(
        notifier_bot,
        result.telegram_id,
        _rejection_notification(result.rejection_reason),
    )
    await message.answer(
        "Penolakan disimpan. Menu admin aktif kembali.",
        reply_markup=admin_reply_keyboard(),
    )
    try:
        text, keyboard = await _queue_payload(app, admin_telegram_id, page)
    except TelMatchError:
        logger.exception("admin_queue_reload_failed")
        await message.answer(
            "Keputusan disimpan, tetapi antrean gagal dimuat ulang.",
            reply_markup=admin_reply_keyboard(),
        )
        return
    await send_screen(message.bot, message.chat.id, text, keyboard)
