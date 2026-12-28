"""Admin Bot main menu, dashboard, and cancellation commands."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.admin_bot.auth import AdminAuthService
from app.admin_bot.handlers import activity, announcements, feedback, reports, users, verification
from app.admin_bot.keyboards import admin_reply_keyboard
from app.admin_bot.navigation import (
    perform_admin_logout,
    replace_callback_screen,
    send_screen,
)
from app.admin_bot.states import (
    AdminActivityStates,
    AdminAnnouncementStates,
    AdminFeedbackStates,
    AdminMenuStates,
    AdminReportStates,
    AdminUserStates,
    AdminVerificationStates,
)
from app.bot.container import AppServices
from app.core.constants import (
    ADMIN_BACK_TO_MENU_LABEL,
    ADMIN_LOGOUT_LABEL,
    ADMIN_MENU_ACTIVITY_LABEL,
    ADMIN_MENU_ANNOUNCEMENT_LABEL,
    ADMIN_MENU_DASHBOARD_LABEL,
    ADMIN_MENU_FEEDBACK_LABEL,
    ADMIN_MENU_LOGOUT_LABEL,
    ADMIN_MENU_REPORTS_LABEL,
    ADMIN_MENU_SHUTDOWN_LABEL,
    ADMIN_MENU_USERS_LABEL,
    ADMIN_MENU_VERIFICATION_LABEL,
    ADMIN_VERIFICATION_NOTIFY_REVIEW_PREFIX,
)
from app.core.exceptions import TelMatchError

router = Router(name="admin_menu")

_MENU_TEXT = (
    "<b>Panel Admin TelMatch</b>\n\n"
    "Pilih fitur admin di bawah ini:\n\n"
    f"• <b>{ADMIN_MENU_VERIFICATION_LABEL}</b> — tinjau pengajuan Campus Outfit\n"
    f"• <b>{ADMIN_MENU_REPORTS_LABEL}</b> — tinjau dan moderasi laporan\n"
    f"• <b>{ADMIN_MENU_USERS_LABEL}</b> — cari dan kelola pengguna\n"
    f"• <b>{ADMIN_MENU_DASHBOARD_LABEL}</b> — lihat statistik pengguna\n"
    f"• <b>{ADMIN_MENU_ANNOUNCEMENT_LABEL}</b> — buat dan kirim pengumuman umum\n"
    f"• <b>{ADMIN_MENU_SHUTDOWN_LABEL}</b> — kirim pengumuman shutdown\n"
    f"• <b>{ADMIN_MENU_FEEDBACK_LABEL}</b> — tinjau laporan bug, kendala, dan saran\n"
    f"• <b>{ADMIN_MENU_ACTIVITY_LABEL}</b> — lihat riwayat tindakan admin\n"
    f"• <b>{ADMIN_MENU_LOGOUT_LABEL}</b> — akhiri sesi admin"
)


def admin_menu_text() -> str:
    return _MENU_TEXT


def _dashboard_text(stats) -> str:
    return (
        "<b>Dashboard TelMatch</b>\n\n"
        f"Total pengguna terdaftar: {stats.total_users}\n"
        f"Pengguna aktif: {stats.active_users}\n"
        f"Campus Outfit menunggu: {stats.pending_verifications}\n"
        f"Campus Outfit disetujui: {stats.approved_verifications}\n"
        f"Campus Outfit ditolak: {stats.rejected_verifications}\n"
        f"Laporan terbuka: {stats.open_reports}\n"
        f"Pengguna ditangguhkan: {stats.suspended_users}\n"
        f"Pengguna dibanned: {stats.banned_users}"
    )


_NON_INPUT_STATES = (
    AdminMenuStates.main,
    AdminAnnouncementStates.menu,
    AdminVerificationStates.list,
    AdminVerificationStates.detail,
    AdminReportStates.list,
    AdminReportStates.detail,
    AdminReportStates.confirm,
    AdminUserStates.menu,
    AdminUserStates.results,
    AdminUserStates.detail,
    AdminUserStates.confirm,
    AdminFeedbackStates.list,
    AdminFeedbackStates.detail,
    AdminActivityStates.list,
)


async def _set_main(state: FSMContext) -> None:
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})


async def send_admin_menu(bot: Bot, chat_id: int, state: FSMContext | None = None) -> None:
    if state is not None:
        await _set_main(state)
    await bot.send_message(chat_id, _MENU_TEXT, reply_markup=admin_reply_keyboard())


async def _send_dashboard_screen(
    bot: Bot, chat_id: int, app: AppServices, admin_telegram_id: int
) -> None:
    stats = await app.admin_service.get_stats(admin_telegram_id)
    await send_screen(bot, chat_id, _dashboard_text(stats), admin_reply_keyboard())


@router.message(Command("menu", "admin"))
async def handle_admin_menu_command(
    message: Message, state: FSMContext, admin_telegram_id: int
) -> None:
    await send_admin_menu(message.bot, message.chat.id, state)


@router.message(Command("cancel", "batal"))
async def handle_admin_cancel(message: Message, state: FSMContext, admin_telegram_id: int) -> None:
    await send_admin_menu(message.bot, message.chat.id, state)


@router.callback_query(F.data == "adm:menu")
async def handle_admin_menu_callback(
    callback: CallbackQuery, state: FSMContext, admin_telegram_id: int
) -> None:
    await callback.answer()
    await _set_main(state)
    await replace_callback_screen(callback, _MENU_TEXT, admin_reply_keyboard())


@router.message(
    StateFilter(*_NON_INPUT_STATES),
    F.text.in_({ADMIN_MENU_DASHBOARD_LABEL}),
)
async def handle_admin_dashboard_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await _set_main(state)
    try:
        stats = await app.admin_service.get_stats(admin_telegram_id)
    except TelMatchError as exc:
        await message.answer(str(exc), reply_markup=admin_reply_keyboard())
        return
    await message.answer(_dashboard_text(stats), reply_markup=admin_reply_keyboard())


@router.message(
    StateFilter(*_NON_INPUT_STATES),
    F.text.in_({ADMIN_MENU_ANNOUNCEMENT_LABEL}),
)
async def handle_admin_announcement_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await _set_main(state)
    try:
        await announcements.send_announcement_menu(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            state,
        )
    except TelMatchError as exc:
        await message.answer(str(exc), reply_markup=admin_reply_keyboard())


@router.message(
    StateFilter(*_NON_INPUT_STATES),
    F.text.in_({ADMIN_MENU_VERIFICATION_LABEL, "Verifikasi Campus Outfit"}),
)
async def handle_admin_verifikasi_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await _set_main(state)
    try:
        await verification.send_verification_queue_screen(
            message.bot, message.chat.id, app, admin_telegram_id, 0, state=state
        )
    except TelMatchError as exc:
        await message.answer(str(exc), reply_markup=admin_reply_keyboard())


@router.message(
    StateFilter(*_NON_INPUT_STATES),
    F.text.in_({ADMIN_MENU_REPORTS_LABEL}),
)
async def handle_admin_laporan_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await _set_main(state)
    try:
        await reports.send_reports_screen(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            "open",
            0,
            state=state,
        )
    except TelMatchError as exc:
        await message.answer(str(exc), reply_markup=admin_reply_keyboard())


@router.message(
    StateFilter(*_NON_INPUT_STATES),
    F.text.in_({ADMIN_MENU_USERS_LABEL, "Manajemen Pengguna"}),
)
async def handle_admin_usr_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
) -> None:
    await _set_main(state)
    await users.send_users_menu_screen(message.bot, message.chat.id, state)


@router.message(
    StateFilter(*_NON_INPUT_STATES),
    F.text.in_({ADMIN_MENU_FEEDBACK_LABEL}),
)
async def handle_admin_feedback_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await _set_main(state)
    try:
        await feedback.send_feedback_screen(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            state=state,
        )
    except TelMatchError as exc:
        await message.answer(str(exc), reply_markup=admin_reply_keyboard())


@router.message(
    StateFilter(*_NON_INPUT_STATES),
    F.text.in_({ADMIN_MENU_ACTIVITY_LABEL, "Aktivitas Admin"}),
)
async def handle_admin_activity_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await _set_main(state)
    try:
        await activity.send_activity_screen(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            0,
            state=state,
        )
    except TelMatchError as exc:
        await message.answer(str(exc), reply_markup=admin_reply_keyboard())


@router.message(
    StateFilter(*_NON_INPUT_STATES),
    F.text.in_({ADMIN_MENU_LOGOUT_LABEL, ADMIN_LOGOUT_LABEL}),
)
async def handle_admin_logout_text(
    message: Message,
    state: FSMContext,
    admin_telegram_id: int,
    admin_auth: AdminAuthService,
) -> None:
    await perform_admin_logout(message.bot, message.chat.id, admin_telegram_id, admin_auth, state)


@router.callback_query(F.data == "adm:dashboard")
async def handle_admin_dashboard(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await _set_main(state)
    try:
        stats = await app.admin_service.get_stats(admin_telegram_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await replace_callback_screen(callback, _dashboard_text(stats), admin_reply_keyboard())


@router.message(AdminMenuStates.main, F.text.regexp(r"^\d+$"))
async def handle_admin_menu_number(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    number = int((message.text or "").strip())
    if number not in range(1, 6):
        await message.answer("Pilihan tidak dikenal. Tekan tombol fitur admin di bawah ini.")
        await send_admin_menu(message.bot, message.chat.id, state)
        return
    await _set_main(state)
    try:
        if number == 1:
            await _send_dashboard_screen(message.bot, message.chat.id, app, admin_telegram_id)
        elif number == 2:
            await verification.send_verification_queue_screen(
                message.bot,
                message.chat.id,
                app,
                admin_telegram_id,
                0,
                state=state,
            )
        elif number == 3:
            await reports.send_reports_screen(
                message.bot,
                message.chat.id,
                app,
                admin_telegram_id,
                "open",
                0,
                state=state,
            )
        elif number == 4:
            await users.send_users_menu_screen(message.bot, message.chat.id, state)
        else:
            await activity.send_activity_screen(
                message.bot,
                message.chat.id,
                app,
                admin_telegram_id,
                0,
                state=state,
            )
    except TelMatchError as exc:
        await send_screen(message.bot, message.chat.id, str(exc), admin_reply_keyboard())


@router.message(
    StateFilter(*_NON_INPUT_STATES),
    F.text == ADMIN_BACK_TO_MENU_LABEL,
)
async def handle_admin_back_to_menu(
    message: Message,
    state: FSMContext,
    admin_telegram_id: int,
) -> None:
    await send_admin_menu(message.bot, message.chat.id, state)


@router.message(
    AdminMenuStates.main,
    ~F.text.startswith("/"),
    ~F.text.startswith(ADMIN_VERIFICATION_NOTIFY_REVIEW_PREFIX),
)
async def handle_admin_menu_invalid(
    message: Message,
    state: FSMContext,
    admin_telegram_id: int,
) -> None:
    await message.answer("Pilihan tidak dikenal. Tekan tombol fitur admin di bawah ini.")
    await send_admin_menu(message.bot, message.chat.id, state)
