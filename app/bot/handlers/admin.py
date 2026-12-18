"""Administrative commands and report review callbacks."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.keyboards.discovery import admin_home_keyboard, admin_report_keyboard
from app.bot.utils.formatting import (
    account_status_label,
    report_category_label,
)
from app.bot.utils.notifications import safe_delete_message
from app.core.exceptions import AdminRequired, TelMatchError
from app.database.models import User
from app.modules.moderation.schemas import ReportView

router = Router(name="admin")

_ACTION_LABELS = {"suspend": "Suspend", "ban": "Ban", "dismiss": "Tolak"}


def _admin_stats_text(stats) -> str:
    return (
        "<b>Panel Admin TelMatch</b>\n\n"
        f"Total pengguna: {stats.total_users}\n"
        f"Email terverifikasi: {stats.verified_users}\n"
        f"Profil lengkap: {stats.profiles}\n"
        f"Match aktif: {stats.active_matches}\n"
        f"Laporan terbuka: {stats.open_reports}\n\n"
        "Perintah: /reports untuk daftar laporan, "
        "/restore &lt;telegram_id&gt; untuk memulihkan akun."
    )


def _report_text(report: ReportView) -> str:
    description = escape(report.description, quote=False) if report.description else "-"
    reported_name = escape(report.reported_name or "-", quote=False)
    reporter_name = escape(report.reporter_name or "-", quote=False)
    return (
        f"<b>Laporan #{report.report_id}</b>\n"
        f"Kategori: {report_category_label(report.category)}\n"
        f"Dilaporkan: {reported_name} (Telegram ID {report.reported_telegram_id})\n"
        f"Status akun: {account_status_label(report.reported_account_status)}\n"
        f"Pelapor: {reporter_name}\n"
        f"Waktu: {report.created_at.strftime('%Y-%m-%d %H:%M UTC')}\n"
        f"Penjelasan: {description}"
    )


async def _send_reports(bot: Bot, chat_id: int, admin_telegram_id: int, app: AppServices) -> None:
    reports = await app.admin_service.list_open_reports(admin_telegram_id, limit=10)
    if not reports:
        await bot.send_message(
            chat_id,
            "Tidak ada laporan terbuka.",
            reply_markup=admin_home_keyboard(),
        )
        return
    await bot.send_message(chat_id, f"<b>Laporan terbuka: {len(reports)}</b>")
    for report in reports:
        await bot.send_message(
            chat_id,
            _report_text(report),
            reply_markup=admin_report_keyboard(report.report_id),
        )


@router.message(Command("admin"))
async def handle_admin_command(message: Message, user: User, app: AppServices) -> None:
    if not app.settings.is_admin(user.telegram_id):
        await message.answer("Akses ditolak.")
        return
    try:
        stats = await app.admin_service.get_stats(user.telegram_id)
    except TelMatchError as exc:
        await message.answer(str(exc))
        return
    await message.answer(_admin_stats_text(stats), reply_markup=admin_home_keyboard())


@router.callback_query(F.data == "admin:home")
async def handle_admin_home(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    if not app.settings.is_admin(user.telegram_id):
        await callback.answer("Akses ditolak.", show_alert=True)
        return
    try:
        stats = await app.admin_service.get_stats(user.telegram_id)
    except AdminRequired:
        await callback.answer("Akses ditolak.", show_alert=True)
        return
    await state.clear()
    await callback.answer()
    if isinstance(callback.message, Message):
        await safe_delete_message(callback.message)
    await callback.bot.send_message(
        callback.from_user.id,
        _admin_stats_text(stats),
        reply_markup=admin_home_keyboard(),
    )


@router.message(Command("reports"))
async def handle_reports_command(message: Message, user: User, app: AppServices) -> None:
    if not app.settings.is_admin(user.telegram_id):
        await message.answer("Akses ditolak.")
        return
    await _send_reports(message.bot, message.chat.id, user.telegram_id, app)


@router.callback_query(F.data == "admin:reports")
async def handle_reports_callback(callback: CallbackQuery, user: User, app: AppServices) -> None:
    if not app.settings.is_admin(user.telegram_id):
        await callback.answer("Akses ditolak.", show_alert=True)
        return
    await callback.answer()
    if isinstance(callback.message, Message):
        await safe_delete_message(callback.message)
    await _send_reports(callback.bot, callback.from_user.id, user.telegram_id, app)


@router.callback_query(F.data.startswith("adm:rv:"))
async def handle_review_report(callback: CallbackQuery, user: User, app: AppServices) -> None:
    if not app.settings.is_admin(user.telegram_id):
        await callback.answer("Akses ditolak.", show_alert=True)
        return
    parts = (callback.data or "").split(":")
    if len(parts) < 4:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        report_id = int(parts[2])
    except ValueError:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    action = parts[3]
    if action not in _ACTION_LABELS:
        await callback.answer("Aksi tidak dikenal.", show_alert=True)
        return
    try:
        await app.admin_service.review_report(
            user.telegram_id,
            report_id,
            action,  # type: ignore[arg-type]
        )
    except AdminRequired:
        await callback.answer("Akses ditolak.", show_alert=True)
        return
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await callback.answer("Tindakan disimpan.")
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(
                (callback.message.text or "") + f"\n\nTindakan: {_ACTION_LABELS[action]}",
            )
        except TelegramAPIError:
            pass


@router.message(Command("restore"))
async def handle_restore_command(
    message: Message,
    command: CommandObject,
    user: User,
    app: AppServices,
) -> None:
    if not app.settings.is_admin(user.telegram_id):
        await message.answer("Akses ditolak.")
        return
    raw = (command.args or "").strip()
    try:
        target_telegram_id = int(raw)
    except ValueError:
        await message.answer("Gunakan format: /restore &lt;telegram_id&gt;")
        return
    try:
        await app.admin_service.restore_user(user.telegram_id, target_telegram_id)
    except TelMatchError as exc:
        await message.answer(escape(str(exc), quote=False))
        return
    await message.answer(f"Akun {target_telegram_id} berhasil dipulihkan.")
