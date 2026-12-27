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
from app.admin_bot.navigation import send_screen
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
from app.core.constants import (
    ADMIN_REPORT_BAN_LABEL,
    ADMIN_REPORT_SUSPEND_LABEL,
    ADMIN_SEARCH_AGAIN_LABEL,
    ADMIN_SEARCH_USER_LABEL,
    ADMIN_USER_RESTORE_LABEL,
    VERIFICATION_STATUS_LABELS,
    WIZARD_CANCEL_LABEL,
)
from app.core.exceptions import TelMatchError
from app.modules.administration.schemas import AdminUserDetail, AdminUserSummary

router = Router(name="admin_users")

_SEARCH_MAX_LENGTH = 100
_ACTION_LABELS = {
    "suspend": "Suspend",
    "ban": "Ban",
    "restore": "Pulihkan",
}
_ACTION_BY_LABEL = {
    ADMIN_REPORT_SUSPEND_LABEL: "suspend",
    ADMIN_REPORT_BAN_LABEL: "ban",
    ADMIN_USER_RESTORE_LABEL: "restore",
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


async def _send_users_menu(
    bot: Bot, chat_id: int, state: FSMContext | None = None
) -> None:
    if state is not None:
        await state.set_state(AdminUserStates.menu)
        await state.set_data({})
    await send_screen(
        bot,
        chat_id,
        "<b>Manajemen Pengguna</b>\n\n"
        "Gunakan pencarian berdasarkan Telegram ID atau nama profil.",
        user_menu_keyboard(),
    )


async def send_users_menu_screen(
    bot: Bot, chat_id: int, state: FSMContext | None = None
) -> None:
    await _send_users_menu(bot, chat_id, state)


async def _send_search_prompt(bot: Bot, chat_id: int, state: FSMContext) -> None:
    await state.set_state(AdminUserStates.waiting_search)
    await state.set_data({})
    await send_screen(
        bot,
        chat_id,
        "Kirim Telegram ID (angka) atau nama profil yang ingin dicari.",
        cancel_keyboard("adm:usr:menu"),
    )


async def _send_user_results(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    users: list[AdminUserSummary],
    query: str,
) -> None:
    await state.set_state(AdminUserStates.results)
    await state.set_data(
        {
            "query": query,
            "user_ids": [user.telegram_id for user in users],
        }
    )
    await send_screen(
        bot,
        chat_id,
        _user_results_text(users, query),
        user_results_keyboard(users),
    )


async def _send_user_detail(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    target_id: int,
) -> str | None:
    try:
        detail = await app.admin_service.get_user_detail(
            admin_telegram_id, target_id
        )
    except TelMatchError as exc:
        return str(exc)
    await state.set_state(AdminUserStates.detail)
    await state.set_data({"telegram_id": target_id})
    await send_screen(
        bot,
        chat_id,
        _user_detail_text(detail),
        _user_detail_keyboard(detail, admin_telegram_id),
    )
    return None


async def _send_user_confirm(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    target_id: int,
    action: str,
) -> str | None:
    try:
        detail = await app.admin_service.get_user_detail(
            admin_telegram_id, target_id
        )
    except TelMatchError as exc:
        return str(exc)
    await state.set_state(AdminUserStates.confirm)
    await state.set_data({"telegram_id": target_id, "action": action})
    name = detail.profile.name if detail.profile else "Tanpa nama"
    prompts = {
        "suspend": "Tangguhkan (suspend) akun ini?",
        "ban": "Ban akun ini?",
        "restore": "Pulihkan akun ini menjadi aktif?",
    }
    await send_screen(
        bot,
        chat_id,
        f"<b>Konfirmasi {_ACTION_LABELS[action]}</b>\n\n"
        f"Pengguna: {safe(name)} (<code>{detail.telegram_id}</code>)\n"
        f"Status saat ini: {safe(account_status_label(detail.account_status))}\n\n"
        f"{prompts[action]}",
        user_confirm_keyboard(action, detail.telegram_id),
    )
    return None


def _status_notification(action: str) -> str | None:
    if action == "suspend":
        return "Akun kamu telah ditangguhkan oleh admin."
    if action == "ban":
        return "Akun kamu telah dibanned oleh admin."
    if action == "restore":
        return "Akun kamu telah dipulihkan oleh admin. Kamu dapat menggunakan TelMatch kembali."
    return None


async def _execute_user_action(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
    target_id: int,
    action: str,
) -> str | None:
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
        return str(exc)

    notification = _status_notification(action)
    if notification is not None:
        await send_user_notification(
            notifier_bot, result.telegram_id, notification
        )
    error = await _send_user_detail(
        bot,
        chat_id,
        state,
        app,
        admin_telegram_id,
        target_id,
    )
    if error:
        await _set_main(state)
        await bot.send_message(
            chat_id,
            "Status akun disimpan, tetapi detail pengguna gagal dimuat ulang.",
            reply_markup=admin_reply_keyboard(),
        )
    return None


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
    await _send_users_menu(callback.bot, callback.from_user.id, state)


@router.callback_query(F.data == "adm:usr:search")
async def handle_user_search_prompt(
    callback: CallbackQuery,
    state: FSMContext,
    admin_telegram_id: int,
) -> None:
    await _send_search_prompt(callback.bot, callback.from_user.id, state)
    await callback.answer()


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
    error = await _send_user_detail(
        callback.bot,
        callback.from_user.id,
        state,
        app,
        admin_telegram_id,
        target_id,
    )
    if error:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer()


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
    error = await _send_user_confirm(
        callback.bot,
        callback.from_user.id,
        state,
        app,
        admin_telegram_id,
        target_id,
        action,
    )
    if error:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer()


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
    error = await _execute_user_action(
        callback.bot,
        callback.from_user.id,
        state,
        app,
        admin_telegram_id,
        notifier_bot,
        target_id,
        action,
    )
    if error:
        await callback.answer(error, show_alert=True)
        return
    await callback.answer(f"{_ACTION_LABELS[action]} disimpan.")


@router.message(AdminUserStates.menu, F.text == ADMIN_SEARCH_USER_LABEL)
async def handle_user_search_text(
    message: Message,
    state: FSMContext,
) -> None:
    await _send_search_prompt(message.bot, message.chat.id, state)


@router.message(AdminUserStates.waiting_search, F.text == WIZARD_CANCEL_LABEL)
async def handle_user_search_cancel(
    message: Message,
    state: FSMContext,
) -> None:
    await _send_users_menu(message.bot, message.chat.id, state)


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
    await _send_user_results(
        message.bot, message.chat.id, state, users, query
    )


@router.message(AdminUserStates.results, F.text.regexp(r"^\d+$"))
async def handle_user_result_number(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    data = await state.get_data()
    ids = data.get("user_ids", [])
    try:
        number = int((message.text or "").strip())
    except ValueError:
        return
    if not isinstance(ids, list) or not 1 <= number <= len(ids):
        await message.answer(
            "Pilihan tidak dikenal. Pilih nomor pengguna yang tersedia."
        )
        return
    target_id = ids[number - 1]
    if not isinstance(target_id, int):
        await message.answer("Pengguna ini sudah tidak tersedia.")
        return
    error = await _send_user_detail(
        message.bot,
        message.chat.id,
        state,
        app,
        admin_telegram_id,
        target_id,
    )
    if error:
        await message.answer(escape(error, quote=False))


@router.message(AdminUserStates.results, F.text == ADMIN_SEARCH_AGAIN_LABEL)
async def handle_user_search_again(
    message: Message,
    state: FSMContext,
) -> None:
    await _send_search_prompt(message.bot, message.chat.id, state)


@router.message(AdminUserStates.detail, F.text.in_(_ACTION_BY_LABEL))
async def handle_user_detail_action(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    data = await state.get_data()
    target_id = data.get("telegram_id")
    if not isinstance(target_id, int):
        await _set_main(state)
        await message.answer(
            "Sesi pengguna sudah berakhir.", reply_markup=admin_reply_keyboard()
        )
        return
    action = _ACTION_BY_LABEL[(message.text or "").strip()]
    error = await _send_user_confirm(
        message.bot,
        message.chat.id,
        state,
        app,
        admin_telegram_id,
        target_id,
        action,
    )
    if error:
        await message.answer(escape(error, quote=False))


@router.message(AdminUserStates.detail, F.text == ADMIN_SEARCH_USER_LABEL)
async def handle_user_detail_search(
    message: Message,
    state: FSMContext,
) -> None:
    await _send_search_prompt(message.bot, message.chat.id, state)


@router.message(AdminUserStates.confirm, F.text)
async def handle_user_confirm_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
) -> None:
    label = (message.text or "").strip()
    data = await state.get_data()
    action = data.get("action")
    target_id = data.get("telegram_id")
    if action not in _ACTION_LABELS or not isinstance(target_id, int):
        await _set_main(state)
        await message.answer(
            "Sesi pengguna sudah berakhir.", reply_markup=admin_reply_keyboard()
        )
        return
    if label == WIZARD_CANCEL_LABEL:
        error = await _send_user_detail(
            message.bot,
            message.chat.id,
            state,
            app,
            admin_telegram_id,
            target_id,
        )
        if error:
            await message.answer(escape(error, quote=False))
        return
    expected = f"Ya, {_ACTION_LABELS[action]}"
    if label != expected:
        return
    error = await _execute_user_action(
        message.bot,
        message.chat.id,
        state,
        app,
        admin_telegram_id,
        notifier_bot,
        target_id,
        action,
    )
    if error:
        await message.answer(escape(error, quote=False))
