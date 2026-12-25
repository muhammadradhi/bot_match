"""User search, inspection, and moderation for the Admin Bot."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.admin_bot.formatting import format_datetime, safe
from app.admin_bot.keyboards import (
    admin_reply_keyboard,
    cancel_keyboard,
    user_confirm_keyboard,
    user_detail_keyboard,
    user_menu_keyboard,
    user_results_keyboard,
)
from app.admin_bot.navigation import (
    hide_reply_keyboard,
    replace_callback_screen,
    send_screen,
)
from app.admin_bot.states import AdminMenuStates, AdminUserStates
from app.bot.container import AppServices
from app.bot.utils.formatting import (
    account_status_label,
    gender_label,
    preference_label,
    report_category_label,
    report_status_label,
)
from app.bot.utils.notifications import send_user_notification
from app.core.constants import VERIFICATION_STATUS_LABELS
from app.core.exceptions import TelMatchError
from app.modules.administration.schemas import AdminUserDetail, AdminUserSummary

router = Router(name="admin_users")

_SEARCH_MAX_LENGTH = 100
_ACTION_LABELS = {
    "suspend": "Suspend",
    "ban": "Ban",
    "restore": "Pulihkan",
}


async def _set_main(state: FSMContext) -> None:
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})


def _parse_id(value: str) -> int | None:
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed > 0 else None


def _verification_label(status: str | None) -> str:
    if status is None:
        return "Belum ada pengajuan"
    return VERIFICATION_STATUS_LABELS.get(status, status)


def _user_results_text(users: list[AdminUserSummary], query: str) -> str:
    lines = [f"<b>Hasil pencarian: {escape(query, quote=False)}</b>", ""]
    if not users:
        lines.append("Tidak ada pengguna yang ditemukan.")
    else:
        for user in users:
            lines.append(
                f"• {safe(user.name or 'Tanpa nama')} — "
                f"Telegram ID <code>{user.telegram_id}</code>"
            )
            lines.append(
                f"  Akun: {safe(account_status_label(user.account_status))} • "
                f"Verifikasi: {safe(_verification_label(user.verification_status))}"
            )
    return "\n".join(lines)


def _user_detail_text(detail: AdminUserDetail) -> str:
    profile = detail.profile
    lines = [
        f"<b>Pengguna: {safe(profile.name if profile else 'Tanpa nama')}</b>",
        "",
        f"Telegram ID: <code>{detail.telegram_id}</code>",
        f"Status akun: <b>{safe(account_status_label(detail.account_status))}</b>",
        f"Verifikasi Campus Outfit: {safe(_verification_label(detail.verification_status))}",
        f"Discovery: {'Aktif' if detail.discovery_enabled else 'Nonaktif'}",
        f"Terdaftar: {format_datetime(detail.created_at)}",
    ]
    if detail.verification_submitted_at is not None:
        lines.append(
            f"Diajukan: {format_datetime(detail.verification_submitted_at)}"
        )
    if detail.verification_decided_at is not None:
        lines.append(f"Ditinjau: {format_datetime(detail.verification_decided_at)}")
    if detail.verification_rejection_reason:
        lines.append(
            f"Alasan penolakan: {safe(detail.verification_rejection_reason)}"
        )

    lines.append("")
    if profile is None:
        lines.append("Profil belum lengkap.")
    else:
        lines.extend(
            [
                "<b>Profil</b>",
                f"Gender: {safe(gender_label(profile.gender))}",
                f"Angkatan: {profile.academic_year}",
                f"Fakultas: {safe(profile.faculty)}",
                f"Preferensi: {safe(preference_label(profile.preference))}",
                "Deskripsi: "
                + (safe(profile.description) if profile.description else "-"),
            ]
        )

    lines.extend(["", "<b>Riwayat Laporan</b>"])
    if not detail.moderation_history:
        lines.append("Belum ada laporan terkait pengguna ini.")
    else:
        for item in detail.moderation_history[:5]:
            role = "Dilaporkan" if item.role == "reported" else "Pelapor"
            lines.append(
                f"• #{item.report_id} ({role}) — "
                f"{safe(report_category_label(item.category))} • "
                f"{safe(report_status_label(item.status))} • "
                f"{format_datetime(item.created_at)}"
            )
    return "\n".join(lines)


def _user_detail_keyboard(
    detail: AdminUserDetail, admin_telegram_id: int
):
    return user_detail_keyboard(
        detail.telegram_id,
        account_status=detail.account_status,
        is_self=detail.telegram_id == admin_telegram_id,
    )


async def _render_user_detail(
    callback: CallbackQuery, app: AppServices, admin_telegram_id: int, target_id: int
) -> None:
    try:
        detail = await app.admin_service.get_user_detail(
            admin_telegram_id, target_id
        )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await replace_callback_screen(
        callback,
        _user_detail_text(detail),
        _user_detail_keyboard(detail, admin_telegram_id),
    )


async def send_users_menu_screen(bot: Bot, chat_id: int) -> None:
    await send_screen(
        bot,
        chat_id,
        "<b>Manajemen Pengguna</b>\n\n"
        "Gunakan pencarian berdasarkan Telegram ID atau nama profil.",
        user_menu_keyboard(),
    )


@router.callback_query(F.data == "adm:usr:menu")
async def handle_user_menu(
    callback: CallbackQuery,
    state: FSMContext,
    admin_telegram_id: int,
) -> None:
    previous_state = await state.get_state()
    await _set_main(state)
    if previous_state == AdminUserStates.waiting_search.state:
        await send_screen(
            callback.bot,
            callback.from_user.id,
            "Pencarian dibatalkan. Menu admin aktif kembali.",
            admin_reply_keyboard(),
        )
    await callback.answer()
    await replace_callback_screen(
        callback,
        "<b>Manajemen Pengguna</b>\n\n"
        "Gunakan pencarian berdasarkan Telegram ID atau nama profil.",
        user_menu_keyboard(),
    )


@router.callback_query(F.data == "adm:usr:search")
async def handle_user_search_prompt(
    callback: CallbackQuery,
    state: FSMContext,
    admin_telegram_id: int,
) -> None:
    await state.set_state(AdminUserStates.waiting_search)
    await callback.answer()
    await hide_reply_keyboard(callback.bot, callback.from_user.id)
    await replace_callback_screen(
        callback,
        "Kirim Telegram ID (angka) atau nama profil yang ingin dicari.",
        cancel_keyboard("adm:usr:menu"),
    )


@router.message(AdminUserStates.waiting_search, F.text)
async def handle_user_search_query(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    query = (message.text or "").strip()
    if query.startswith("/"):
        await message.answer(
            "Kirim Telegram ID atau nama profil, atau tekan Batal.",
            reply_markup=cancel_keyboard("adm:usr:menu"),
        )
        return
    if not query or len(query) > _SEARCH_MAX_LENGTH:
        await message.answer(
            "Kata kunci wajib diisi dan maksimal "
            f"{_SEARCH_MAX_LENGTH} karakter.",
            reply_markup=cancel_keyboard("adm:usr:menu"),
        )
        return
    try:
        users = await app.admin_service.search_users(
            admin_telegram_id, query, limit=10
        )
    except TelMatchError as exc:
        await message.answer(
            escape(str(exc), quote=False),
            reply_markup=cancel_keyboard("adm:usr:menu"),
        )
        return
    await _set_main(state)
    await message.answer(
        "Pencarian selesai. Menu admin aktif kembali.",
        reply_markup=admin_reply_keyboard(),
    )
    await send_screen(
        message.bot,
        message.chat.id,
        _user_results_text(users, query),
        user_results_keyboard(users),
    )


@router.callback_query(F.data.startswith("adm:usr:view:"))
async def handle_user_view(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 4:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    target_id = _parse_id(parts[3])
    if target_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    await _set_main(state)
    await _render_user_detail(callback, app, admin_telegram_id, target_id)


@router.callback_query(F.data.startswith("adm:usr:confirm:"))
async def handle_user_action_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 5:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    action = parts[3]
    target_id = _parse_id(parts[4])
    if action not in _ACTION_LABELS or target_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    await _set_main(state)
    try:
        detail = await app.admin_service.get_user_detail(
            admin_telegram_id, target_id
        )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    name = detail.profile.name if detail.profile else "Tanpa nama"
    prompts = {
        "suspend": "Tangguhkan (suspend) akun ini?",
        "ban": "Ban akun ini?",
        "restore": "Pulihkan akun ini menjadi aktif?",
    }
    await callback.answer()
    await replace_callback_screen(
        callback,
        f"<b>Konfirmasi {_ACTION_LABELS[action]}</b>\n\n"
        f"Pengguna: {safe(name)} (<code>{detail.telegram_id}</code>)\n"
        f"Status saat ini: {safe(account_status_label(detail.account_status))}\n\n"
        f"{prompts[action]}",
        user_confirm_keyboard(action, detail.telegram_id),
    )


def _status_notification(action: str) -> str | None:
    if action == "suspend":
        return "Akun kamu telah ditangguhkan oleh admin."
    if action == "ban":
        return "Akun kamu telah dibanned oleh admin."
    if action == "restore":
        return "Akun kamu telah dipulihkan oleh admin. Kamu dapat menggunakan TelMatch kembali."
    return None


@router.callback_query(F.data.startswith("adm:usr:do:"))
async def handle_user_action_do(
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
    action = parts[3]
    target_id = _parse_id(parts[4])
    if action not in _ACTION_LABELS or target_id is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    await _set_main(state)
    try:
        if action == "suspend":
            result = await app.admin_service.suspend_user(
                admin_telegram_id, target_id
            )
        elif action == "ban":
            result = await app.admin_service.ban_user(
                admin_telegram_id, target_id
            )
        else:
            result = await app.admin_service.restore_user(
                admin_telegram_id, target_id
            )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await callback.answer(f"{_ACTION_LABELS[action]} disimpan.")
    notification = _status_notification(action)
    if notification is not None:
        await send_user_notification(
            notifier_bot, result.telegram_id, notification
        )
    try:
        detail = await app.admin_service.get_user_detail(
            admin_telegram_id, target_id
        )
    except TelMatchError:
        await replace_callback_screen(
            callback,
            "Status akun disimpan, tetapi detail pengguna gagal dimuat ulang.",
            admin_reply_keyboard(),
        )
        return
    await replace_callback_screen(
        callback,
        _user_detail_text(detail),
        _user_detail_keyboard(detail, admin_telegram_id),
    )
