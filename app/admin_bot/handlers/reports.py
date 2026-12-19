"""Report queue and moderation actions for the Admin Bot."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from app.admin_bot.formatting import format_datetime, safe
from app.admin_bot.keyboards import (
    back_menu_keyboard,
    report_detail_keyboard,
    report_list_keyboard,
)
from app.admin_bot.navigation import replace_callback_screen
from app.bot.container import AppServices
from app.bot.utils.formatting import (
    account_status_label,
    report_category_label,
    report_status_label,
)
from app.bot.utils.notifications import send_user_notification
from app.core.constants import ReportStatus
from app.core.exceptions import TelMatchError
from app.modules.moderation.schemas import ReportView

router = Router(name="admin_reports")

_PAGE_SIZE = 5
_VALID_STATUSES = {status.value for status in ReportStatus}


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


async def send_reports_screen(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    admin_telegram_id: int,
    status: str = "open",
    page: int = 0,
) -> None:
    text, keyboard = await _reports_payload(app, admin_telegram_id, status, page)
    from app.admin_bot.navigation import send_screen

    await send_screen(bot, chat_id, text, keyboard)


async def _reports_payload(
    app: AppServices, admin_telegram_id: int, status: str, page: int
) -> tuple[str, object]:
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
    return _reports_text(reports, status=status, page=page, total=total), keyboard


@router.callback_query(F.data.startswith("adm:rep:list:"))
async def handle_report_list(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await state.clear()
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
        text, keyboard = await _reports_payload(
            app, admin_telegram_id, status, page
        )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await replace_callback_screen(callback, text, keyboard)


@router.callback_query(F.data.startswith("adm:rep:view:"))
async def handle_report_view(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await state.clear()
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
    try:
        report = await app.admin_service.get_report_detail(
            admin_telegram_id, report_id
        )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await replace_callback_screen(
        callback,
        _report_detail_text(report),
        report_detail_keyboard(report.report_id, status=report.status, page=page),
    )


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


@router.callback_query(F.data.startswith("adm:rep:act:"))
async def handle_report_action(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
) -> None:
    await state.clear()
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
    try:
        result = await app.admin_service.review_report(
            admin_telegram_id, report_id, action  # type: ignore[arg-type]
        )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await callback.answer("Tindakan disimpan.")
    notification = _moderation_notification(action)
    if result.target_telegram_id is not None and notification is not None:
        await send_user_notification(
            notifier_bot, result.target_telegram_id, notification
        )

    try:
        report = await app.admin_service.get_report_detail(
            admin_telegram_id, report_id
        )
    except TelMatchError:
        await replace_callback_screen(
            callback,
            "Tindakan disimpan, tetapi detail laporan gagal dimuat ulang.",
            back_menu_keyboard(),
        )
        return
    await replace_callback_screen(
        callback,
        _report_detail_text(report),
        report_detail_keyboard(report.report_id, status=report.status, page=page),
    )
