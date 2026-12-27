"""Report queue and moderation actions for the Admin Bot."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardMarkup

from app.admin_bot.formatting import format_datetime, safe
from app.admin_bot.keyboards import (
    admin_reply_keyboard,
    report_confirm_keyboard,
    report_detail_keyboard,
    report_list_keyboard,
)
from app.admin_bot.navigation import replace_callback_screen, send_screen
from app.admin_bot.states import AdminMenuStates, AdminReportStates
from app.bot.container import AppServices
from app.bot.utils.formatting import (
    account_status_label,
    report_category_label,
    report_status_label,
)
from app.bot.utils.notifications import send_user_notification
from app.core.constants import (
    ADMIN_NEXT_LABEL,
    ADMIN_PREV_LABEL,
    ADMIN_REPORT_BAN_LABEL,
    ADMIN_REPORT_DISMISS_LABEL,
    ADMIN_REPORT_SUSPEND_LABEL,
    REPORT_STATUS_LABELS,
    WIZARD_CANCEL_LABEL,
    ReportStatus,
)
from app.core.exceptions import TelMatchError
from app.modules.moderation.schemas import ReportView

router = Router(name="admin_reports")

_PAGE_SIZE = 5
_VALID_STATUSES = {status.value for status in ReportStatus}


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


def _report_detail_text(report: ReportView) -> str:
    description = (
        escape(report.description, quote=False) if report.description else "-"
    )
    lines = [
        f"<b>Laporan #{report.report_id}</b>",
        "",
        f"Status: <b>{safe(report_status_label(report.status))}</b>",
        f"Kategori: {safe(report_category_label(report.category))}",
        f"Dilaporkan: {safe(report.reported_name or '-')} "
        f"(Telegram ID <code>{report.reported_telegram_id}</code>)",
        f"Status akun: {safe(account_status_label(report.reported_account_status))}",
        f"Pelapor: {safe(report.reporter_name or '-')}",
        f"Waktu laporan: {format_datetime(report.created_at)}",
        f"Waktu tinjauan: {format_datetime(report.reviewed_at)}",
        f"Penjelasan: {description}",
    ]
    return "\n".join(lines)


def _reports_text(
    reports: list[ReportView], *, status: str, page: int, total: int
) -> str:
    lines = [f"<b>Laporan: {safe(report_status_label(status))}</b>", ""]
    if not reports:
        lines.append("Tidak ada laporan pada status ini.")
    else:
        for report in reports:
            lines.append(
                f"• <b>#{report.report_id}</b> — "
                f"{safe(report_category_label(report.category))} • "
                f"{safe(report.reported_name or '-')} "
                f"(<code>{report.reported_telegram_id}</code>)"
            )
            lines.append(f"  Status: {safe(report_status_label(report.status))}")
    lines.extend(["", f"Halaman {page + 1} • Total: {total}"])
    return "\n".join(lines)


async def _reports_payload(
    app: AppServices, admin_telegram_id: int, status: str, page: int
) -> tuple[str, ReplyKeyboardMarkup, list[int], int]:
    total = await app.admin_service.count_reports(admin_telegram_id, status)
    if total <= 0:
        page = 0
        reports: list[ReportView] = []
    else:
        last_page = (total - 1) // _PAGE_SIZE
        page = min(page, last_page)
        reports = await app.admin_service.list_reports(
            admin_telegram_id,
            status,
            limit=_PAGE_SIZE,
            offset=page * _PAGE_SIZE,
        )
    has_next = page * _PAGE_SIZE + len(reports) < total
    keyboard = report_list_keyboard(
        reports,
        status=status,
        page=page,
        has_prev=page > 0,
        has_next=has_next,
    )
    ids = [report.report_id for report in reports]
    return (
        _reports_text(reports, status=status, page=page, total=total),
        keyboard,
        ids,
        page,
    )


async def _send_reports(
    bot: Bot,
    chat_id: int,
    state: FSMContext | None,
    app: AppServices,
    admin_telegram_id: int,
    status: str,
    page: int,
) -> None:
    text, keyboard, ids, resolved = await _reports_payload(
        app, admin_telegram_id, status, page
    )
    if state is not None:
        await state.set_state(AdminReportStates.list)
        await state.set_data(
            {"status": status, "page": resolved, "report_ids": ids}
        )
    await send_screen(bot, chat_id, text, keyboard)


async def send_reports_screen(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    admin_telegram_id: int,
    status: str = "open",
    page: int = 0,
    *,
    state: FSMContext | None = None,
) -> None:
    await _send_reports(
        bot, chat_id, state, app, admin_telegram_id, status, page
    )


async def _send_report_detail(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    report_id: int,
    status: str,
    page: int,
) -> str | None:
    try:
        report = await app.admin_service.get_report_detail(
            admin_telegram_id, report_id
        )
    except TelMatchError as exc:
        return str(exc)
    await state.set_state(AdminReportStates.detail)
    await state.set_data(
        {"status": status, "page": page, "report_id": report_id}
    )
    await send_screen(
        bot,
        chat_id,
        _report_detail_text(report),
        report_detail_keyboard(report.report_id, status=report.status, page=page),
    )
    return None


def _moderation_notification(action: str) -> str | None:
    if action == "suspend":
        return (
            "Akun kamu telah <b>ditangguhkan</b> oleh admin setelah "
            "peninjauan laporan pelanggaran."
        )
    if action == "ban":
        return (
            "Akun kamu telah <b>dibanned</b> oleh admin setelah "
            "peninjauan laporan pelanggaran."
        )
    return None


async def _send_report_confirmation(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    *,
    action: str,
    status: str,
    page: int,
    report_id: int,
) -> str | None:
    try:
        report = await app.admin_service.get_report_detail(
            admin_telegram_id, report_id
        )
    except TelMatchError as exc:
        return str(exc)
    await state.set_state(AdminReportStates.confirm)
    await state.set_data(
        {
            "action": action,
            "status": status,
            "page": page,
            "report_id": report_id,
        }
    )
    label = "Suspend" if action == "suspend" else "Ban"
    reported_name = escape(report.reported_name or "-", quote=False)
    account_status = escape(
        account_status_label(report.reported_account_status), quote=False
    )
    text = (
        f"<b>Konfirmasi {label}</b>\n\n"
        f"Laporan #{report.report_id}\n"
        f"Dilaporkan: {reported_name} "
        f"(<code>{report.reported_telegram_id}</code>)\n"
        f"Status akun: {account_status}\n\n"
        f"Terapkan {label} pada akun ini?"
    )
    await send_screen(
        bot,
        chat_id,
        text,
        report_confirm_keyboard(
            action, status=status, page=page, report_id=report_id
        ),
    )
    return None


async def _execute_report_action(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
    *,
    action: str,
    status: str,
    page: int,
    report_id: int,
) -> str | None:
    try:
        result = await app.admin_service.review_report(
            admin_telegram_id, report_id, action  # type: ignore[arg-type]
        )
    except TelMatchError as exc:
        return str(exc)

    notification = _moderation_notification(action)
    if result.target_telegram_id is not None and notification is not None:
        await send_user_notification(
            notifier_bot, result.target_telegram_id, notification
        )
    try:
        return await _send_report_detail(
            bot,
            chat_id,
            state,
            app,
            admin_telegram_id,
            report_id,
            status,
            page,
        )
    except TelMatchError:
        await _set_main(state)
        await bot.send_message(
            chat_id,
            "Tindakan disimpan, tetapi detail laporan gagal dimuat ulang.",
            reply_markup=admin_reply_keyboard(),
        )
        return None


@router.callback_query(F.data.startswith("adm:rep:list:"))
async def handle_report_list(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 5:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    status = parts[3]
    page = _parse_part(parts[4])
    if status not in _VALID_STATUSES or page is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        text, keyboard, ids, resolved = await _reports_payload(
            app, admin_telegram_id, status, page
        )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await _set_main(state)
    await state.set_state(AdminReportStates.list)
    await state.set_data(
        {"status": status, "page": resolved, "report_ids": ids}
    )
    await callback.answer()
    await replace_callback_screen(callback, text, keyboard)


@router.callback_query(F.data.startswith("adm:rep:view:"))
async def handle_report_view(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 6:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    status = parts[3]
    page = _parse_part(parts[4])
    report_id = _parse_id(parts[5])
    if status not in _VALID_STATUSES or page is None or report_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    error = await _send_report_detail(
        callback.bot,
        callback.from_user.id,
        state,
        app,
        admin_telegram_id,
        report_id,
        status,
        page,
    )
    if error:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer()


@router.callback_query(F.data.startswith("adm:rep:confirm:"))
async def handle_report_action_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 7:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    action = parts[3]
    status = parts[4]
    page = _parse_part(parts[5])
    report_id = _parse_id(parts[6])
    if (
        action not in {"suspend", "ban"}
        or status not in _VALID_STATUSES
        or page is None
        or report_id is None
    ):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    error = await _send_report_confirmation(
        callback.bot,
        callback.from_user.id,
        state,
        app,
        admin_telegram_id,
        action=action,
        status=status,
        page=page,
        report_id=report_id,
    )
    if error:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer()


@router.callback_query(F.data.startswith("adm:rep:act:"))
async def handle_report_action(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 7:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    action = parts[3]
    status = parts[4]
    page = _parse_part(parts[5])
    report_id = _parse_id(parts[6])
    if (
        action not in {"dismiss", "suspend", "ban"}
        or status not in _VALID_STATUSES
        or page is None
        or report_id is None
    ):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    if action in {"suspend", "ban"}:
        error = await _send_report_confirmation(
            callback.bot,
            callback.from_user.id,
            state,
            app,
            admin_telegram_id,
            action=action,
            status=status,
            page=page,
            report_id=report_id,
        )
        if error:
            await callback.answer(error, show_alert=True)
            return
        await callback.answer()
        return
    error = await _execute_report_action(
        callback.bot,
        callback.from_user.id,
        state,
        app,
        admin_telegram_id,
        notifier_bot,
        action=action,
        status=status,
        page=page,
        report_id=report_id,
    )
    if error:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer("Tindakan disimpan.")


@router.callback_query(F.data.startswith("adm:rep:do:"))
async def handle_report_action_do(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 7:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    action = parts[3]
    status = parts[4]
    page = _parse_part(parts[5])
    report_id = _parse_id(parts[6])
    if (
        action not in {"suspend", "ban"}
        or status not in _VALID_STATUSES
        or page is None
        or report_id is None
    ):
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    error = await _execute_report_action(
        callback.bot,
        callback.from_user.id,
        state,
        app,
        admin_telegram_id,
        notifier_bot,
        action=action,
        status=status,
        page=page,
        report_id=report_id,
    )
    if error:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer("Tindakan disimpan.")


@router.message(AdminReportStates.list, F.text.regexp(r"^\d+$"))
async def handle_report_queue_number(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    data = await state.get_data()
    ids = data.get("report_ids", [])
    status = data.get("status", "open")
    page = data.get("page", 0)
    if status not in _VALID_STATUSES:
        status = "open"
    if not isinstance(page, int) or page < 0:
        page = 0
    try:
        number = int((message.text or "").strip())
    except ValueError:
        return
    if not isinstance(ids, list) or not 1 <= number <= len(ids):
        await message.answer(
            "Pilihan tidak dikenal. Pilih nomor laporan yang tersedia."
        )
        return
    report_id = ids[number - 1]
    if not isinstance(report_id, int):
        await message.answer("Laporan ini sudah tidak tersedia.")
        return
    error = await _send_report_detail(
        message.bot,
        message.chat.id,
        state,
        app,
        admin_telegram_id,
        report_id,
        status,
        page,
    )
    if error:
        await message.answer(escape(error, quote=False))


def _status_from_label(label: str) -> str | None:
    for value, text in REPORT_STATUS_LABELS.items():
        if text == label:
            return value
    return None


@router.message(AdminReportStates.list, F.text)
async def handle_report_list_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    label = (message.text or "").strip()
    status = _status_from_label(label)
    if status is not None:
        await _send_reports(
            message.bot,
            message.chat.id,
            state,
            app,
            admin_telegram_id,
            status,
            0,
        )
        return
    data = await state.get_data()
    current_status = data.get("status", "open")
    if current_status not in _VALID_STATUSES:
        current_status = "open"
    page = data.get("page", 0)
    if not isinstance(page, int) or page < 0:
        page = 0
    if label == ADMIN_PREV_LABEL:
        await _send_reports(
            message.bot,
            message.chat.id,
            state,
            app,
            admin_telegram_id,
            current_status,
            max(0, page - 1),
        )
        return
    if label == ADMIN_NEXT_LABEL:
        await _send_reports(
            message.bot,
            message.chat.id,
            state,
            app,
            admin_telegram_id,
            current_status,
            page + 1,
        )


@router.message(AdminReportStates.detail, F.text)
async def handle_report_detail_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
) -> None:
    label = (message.text or "").strip()
    data = await state.get_data()
    report_id = data.get("report_id")
    status = data.get("status", "open")
    page = data.get("page", 0)
    if (
        not isinstance(report_id, int)
        or status not in _VALID_STATUSES
        or not isinstance(page, int)
        or page < 0
    ):
        await _set_main(state)
        await message.answer(
            "Sesi laporan sudah berakhir.", reply_markup=admin_reply_keyboard()
        )
        return
    if label == "Kembali ke Daftar":
        try:
            await _send_reports(
                message.bot,
                message.chat.id,
                state,
                app,
                admin_telegram_id,
                status,
                page,
            )
        except TelMatchError as exc:
            await message.answer(escape(str(exc), quote=False))
        return
    action: str | None = None
    if label == ADMIN_REPORT_SUSPEND_LABEL:
        action = "suspend"
    elif label == ADMIN_REPORT_BAN_LABEL:
        action = "ban"
    elif label == ADMIN_REPORT_DISMISS_LABEL:
        action = "dismiss"
    if action is None:
        return
    if action in {"suspend", "ban"}:
        error = await _send_report_confirmation(
            message.bot,
            message.chat.id,
            state,
            app,
            admin_telegram_id,
            action=action,
            status=status,
            page=page,
            report_id=report_id,
        )
        if error:
            await message.answer(escape(error, quote=False))
        return
    error = await _execute_report_action(
        message.bot,
        message.chat.id,
        state,
        app,
        admin_telegram_id,
        notifier_bot,
        action=action,
        status=status,
        page=page,
        report_id=report_id,
    )
    if error:
        await message.answer(escape(error, quote=False))


@router.message(AdminReportStates.confirm, F.text)
async def handle_report_confirm_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
) -> None:
    label = (message.text or "").strip()
    data = await state.get_data()
    action = data.get("action")
    status = data.get("status", "open")
    page = data.get("page", 0)
    report_id = data.get("report_id")
    if (
        action not in {"suspend", "ban"}
        or status not in _VALID_STATUSES
        or not isinstance(page, int)
        or page < 0
        or not isinstance(report_id, int)
    ):
        await _set_main(state)
        await message.answer(
            "Sesi laporan sudah berakhir.", reply_markup=admin_reply_keyboard()
        )
        return
    if label == WIZARD_CANCEL_LABEL:
        error = await _send_report_detail(
            message.bot,
            message.chat.id,
            state,
            app,
            admin_telegram_id,
            report_id,
            status,
            page,
        )
        if error:
            await message.answer(escape(error, quote=False))
        return
    expected = f"Ya, {'Suspend' if action == 'suspend' else 'Ban'}"
    if label != expected:
        return
    error = await _execute_report_action(
        message.bot,
        message.chat.id,
        state,
        app,
        admin_telegram_id,
        notifier_bot,
        action=action,
        status=status,
        page=page,
        report_id=report_id,
    )
    if error:
        await message.answer(escape(error, quote=False))
