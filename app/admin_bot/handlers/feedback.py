"""User Feedback queue and status management for the Admin Bot."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, ReplyKeyboardMarkup

from app.admin_bot.formatting import format_datetime, safe
from app.admin_bot.keyboards import (
    admin_reply_keyboard,
    feedback_detail_keyboard,
    feedback_list_keyboard,
)
from app.admin_bot.navigation import send_screen
from app.admin_bot.states import AdminFeedbackStates, AdminMenuStates
from app.bot.container import AppServices
from app.core.constants import (
    ADMIN_BACK_TO_MENU_LABEL,
    ADMIN_FEEDBACK_MARK_RESOLVED_LABEL,
    ADMIN_FEEDBACK_MARK_REVIEWED_LABEL,
    ADMIN_NEXT_LABEL,
    ADMIN_PREV_LABEL,
    ADMIN_REFRESH_LABEL,
    FEEDBACK_CATEGORY_DISPLAY_LABELS,
    FEEDBACK_STATUS_LABELS,
    FeedbackStatus,
)
from app.core.exceptions import TelMatchError
from app.modules.feedback.schemas import FeedbackView

router = Router(name="admin_feedback")

_PAGE_SIZE = 5
_VALID_STATUSES = {status.value for status in FeedbackStatus}


async def _set_main(state: FSMContext) -> None:
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})


def _category_label(category: str) -> str:
    return FEEDBACK_CATEGORY_DISPLAY_LABELS.get(category, category)


def _status_label(status: str) -> str:
    return FEEDBACK_STATUS_LABELS.get(status, status)


def _status_from_label(label: str) -> str | None:
    for value, text in FEEDBACK_STATUS_LABELS.items():
        if text == label:
            return value
    return None


def _feedback_detail_text(feedback: FeedbackView) -> str:
    username_line = (
        f"@{safe(feedback.user_telegram_username)}" if feedback.user_telegram_username else "-"
    )
    name_line = safe(feedback.user_display_name) if feedback.user_display_name else "-"
    notif_line = (
        "Terkirim"
        if feedback.notification_delivered
        else f"Gagal ({safe(feedback.notification_error or 'unknown')})"
    )
    lines = [
        f"<b>User Feedback #{feedback.feedback_id}</b>",
        "",
        f"Status: <b>{safe(_status_label(feedback.status))}</b>",
        f"Kategori: {safe(_category_label(feedback.category))}",
        f"Pelapor: {name_line} ({username_line})",
        f"Telegram ID: <code>{feedback.user_telegram_id}</code>",
        f"Waktu laporan: {format_datetime(feedback.created_at)}",
        f"Notifikasi admin: {notif_line}",
    ]
    if feedback.reviewed_at is not None:
        lines.append(f"Waktu ditinjau: {format_datetime(feedback.reviewed_at)}")
    if feedback.resolved_at is not None:
        lines.append(f"Waktu selesai: {format_datetime(feedback.resolved_at)}")
    if feedback.reviewed_by_admin_telegram_id is not None:
        lines.append(f"Ditinjau oleh admin: {feedback.reviewed_by_admin_telegram_id}")
    lines.extend(["", "<b>Pesan:</b>", safe(feedback.message)])
    return "\n".join(lines)


def _feedback_list_text(
    items: list[FeedbackView],
    *,
    status: str,
    page: int,
    total: int,
    undelivered: int,
) -> str:
    lines = [f"<b>User Feedback: {safe(_status_label(status))}</b>", ""]
    if undelivered > 0:
        lines.append(f"⚠️ Notifikasi gagal terkirim: <b>{undelivered}</b> laporan")
        lines.append("")
    if not items:
        lines.append("Tidak ada feedback pada status ini.")
    else:
        for index, item in enumerate(items, start=1):
            name = safe(item.user_display_name or f"TG {item.user_telegram_id}")
            notif_flag = "" if item.notification_delivered else " • ⚠️ Notif gagal"
            lines.append(
                f"{index}. <b>#{item.feedback_id}</b> — "
                f"{safe(_category_label(item.category))} • {name}{notif_flag}"
            )
            lines.append(f"   {format_datetime(item.created_at)}")
    lines.extend(["", f"Halaman {page + 1} • Total: {total}"])
    return "\n".join(lines)


async def _feedback_payload(
    app: AppServices,
    admin_telegram_id: int,
    status: str,
    page: int,
) -> tuple[str, ReplyKeyboardMarkup, list[int], int]:
    total = await app.feedback_service.count_feedback(admin_telegram_id, status)
    undelivered = await app.feedback_service.count_undelivered(admin_telegram_id)
    if total <= 0:
        page = 0
        items: list[FeedbackView] = []
    else:
        last_page = (total - 1) // _PAGE_SIZE
        page = min(page, last_page)
        items = await app.feedback_service.list_feedback(
            admin_telegram_id,
            status,
            limit=_PAGE_SIZE,
            offset=page * _PAGE_SIZE,
        )
    has_next = page * _PAGE_SIZE + len(items) < total
    keyboard = feedback_list_keyboard(
        items,
        has_prev=page > 0,
        has_next=has_next,
    )
    ids = [item.feedback_id for item in items]
    return (
        _feedback_list_text(
            items,
            status=status,
            page=page,
            total=total,
            undelivered=undelivered,
        ),
        keyboard,
        ids,
        page,
    )


async def send_feedback_screen(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    admin_telegram_id: int,
    status: str = FeedbackStatus.PENDING.value,
    page: int = 0,
    *,
    state: FSMContext | None = None,
) -> None:
    text, keyboard, ids, resolved = await _feedback_payload(
        app, admin_telegram_id, status, page
    )
    if state is not None:
        await state.set_state(AdminFeedbackStates.list)
        await state.set_data({"status": status, "page": resolved, "feedback_ids": ids})
    await send_screen(bot, chat_id, text, keyboard)


async def _send_feedback_detail(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    feedback_id: int,
    status: str,
    page: int,
) -> str | None:
    try:
        detail = await app.feedback_service.get_feedback_detail(admin_telegram_id, feedback_id)
    except TelMatchError as exc:
        return str(exc)
    await state.set_state(AdminFeedbackStates.detail)
    await state.set_data({"status": status, "page": page, "feedback_id": feedback_id})
    await send_screen(
        bot,
        chat_id,
        _feedback_detail_text(detail),
        feedback_detail_keyboard(status=detail.status),
    )
    return None


@router.message(AdminFeedbackStates.list, F.text.regexp(r"^\d+$"))
async def handle_feedback_list_number(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    data = await state.get_data()
    ids = data.get("feedback_ids", [])
    status = data.get("status", FeedbackStatus.PENDING.value)
    page = data.get("page", 0)
    if status not in _VALID_STATUSES:
        status = FeedbackStatus.PENDING.value
    if not isinstance(page, int) or page < 0:
        page = 0
    number = int((message.text or "").strip())
    if not isinstance(ids, list) or not 1 <= number <= len(ids):
        await message.answer("Pilihan tidak dikenal. Pilih nomor feedback yang tersedia.")
        return
    feedback_id = ids[number - 1]
    if not isinstance(feedback_id, int):
        await message.answer("Feedback ini sudah tidak tersedia.")
        return
    error = await _send_feedback_detail(
        message.bot,
        message.chat.id,
        state,
        app,
        admin_telegram_id,
        feedback_id,
        status,
        page,
    )
    if error:
        await message.answer(escape(error, quote=False))


@router.message(AdminFeedbackStates.list, F.text)
async def handle_feedback_list_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    label = (message.text or "").strip()
    if label == ADMIN_BACK_TO_MENU_LABEL:
        from app.admin_bot.handlers.menu import send_admin_menu

        await send_admin_menu(message.bot, message.chat.id, state)
        return
    new_status = _status_from_label(label)
    if new_status is not None:
        try:
            await send_feedback_screen(
                message.bot,
                message.chat.id,
                app,
                admin_telegram_id,
                new_status,
                0,
                state=state,
            )
        except TelMatchError as exc:
            await message.answer(escape(str(exc), quote=False))
        return
    data = await state.get_data()
    current_status = data.get("status", FeedbackStatus.PENDING.value)
    if current_status not in _VALID_STATUSES:
        current_status = FeedbackStatus.PENDING.value
    page = data.get("page", 0)
    if not isinstance(page, int) or page < 0:
        page = 0
    target_page: int | None = None
    if label == ADMIN_REFRESH_LABEL:
        target_page = page
    elif label == ADMIN_PREV_LABEL:
        target_page = max(0, page - 1)
    elif label == ADMIN_NEXT_LABEL:
        target_page = page + 1
    if target_page is None:
        return
    try:
        await send_feedback_screen(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            current_status,
            target_page,
            state=state,
        )
    except TelMatchError as exc:
        await message.answer(escape(str(exc), quote=False))


@router.message(AdminFeedbackStates.detail, F.text)
async def handle_feedback_detail_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    label = (message.text or "").strip()
    data = await state.get_data()
    feedback_id = data.get("feedback_id")
    status = data.get("status", FeedbackStatus.PENDING.value)
    page = data.get("page", 0)
    if (
        not isinstance(feedback_id, int)
        or status not in _VALID_STATUSES
        or not isinstance(page, int)
        or page < 0
    ):
        await _set_main(state)
        await message.answer("Sesi feedback sudah berakhir.", reply_markup=admin_reply_keyboard())
        return
    if label == "Kembali ke Daftar":
        try:
            await send_feedback_screen(
                message.bot,
                message.chat.id,
                app,
                admin_telegram_id,
                status,
                page,
                state=state,
            )
        except TelMatchError as exc:
            await message.answer(escape(str(exc), quote=False))
        return
    new_status: str | None = None
    if label == ADMIN_FEEDBACK_MARK_REVIEWED_LABEL:
        new_status = FeedbackStatus.REVIEWED.value
    elif label == ADMIN_FEEDBACK_MARK_RESOLVED_LABEL:
        new_status = FeedbackStatus.RESOLVED.value
    if new_status is None:
        return
    try:
        await app.feedback_service.update_feedback_status(
            admin_telegram_id, feedback_id, new_status
        )
    except TelMatchError as exc:
        await message.answer(escape(str(exc), quote=False))
        return
    error = await _send_feedback_detail(
        message.bot,
        message.chat.id,
        state,
        app,
        admin_telegram_id,
        feedback_id,
        status,
        page,
    )
    if error:
        await message.answer(escape(error, quote=False))
