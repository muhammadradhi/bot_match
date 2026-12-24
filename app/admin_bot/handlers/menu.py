"""Admin Bot main menu, dashboard, and cancellation commands."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.admin_bot.auth import AdminAuthService
from app.admin_bot.handlers import activity, reports, users, verification
from app.admin_bot.keyboards import admin_reply_keyboard, back_menu_keyboard, main_menu_keyboard
from app.admin_bot.navigation import replace_callback_screen, send_screen
from app.admin_bot.states import AdminMenuStates
from app.bot.container import AppServices
from app.bot.keyboards.reply import remove_keyboard
from app.core.exceptions import TelMatchError

router = Router(name="admin_menu")

_MENU_TEXT = (
    "<b>@TMADMN_bot • Panel Admin TelMatch</b>\n\n"
    "Pilih menu di bawah ini (ketik angka 1-5 atau tekan tombol):\n"
    "1. Dashboard — ringkasan statistik\n"
    "2. Verifikasi Campus Outfit — tinjau pengajuan foto\n"
    "3. Laporan — kelola laporan pengguna\n"
    "4. Manajemen Pengguna — cari dan moderasi akun\n"
    "5. Aktivitas Admin — riwayat tindakan admin"
)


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


async def send_admin_menu(
    bot: Bot, chat_id: int, state: FSMContext | None = None
) -> None:
    if state is not None:
        await state.set_state(AdminMenuStates.main)
        await state.set_data({})
    await bot.send_message(
        chat_id, _MENU_TEXT, reply_markup=admin_reply_keyboard()
    )


async def _send_dashboard_screen(
    bot: Bot, chat_id: int, app: AppServices, admin_telegram_id: int
) -> None:
    stats = await app.admin_service.get_stats(admin_telegram_id)
    await send_screen(bot, chat_id, _dashboard_text(stats), back_menu_keyboard())


@router.message(Command("menu", "admin"))
async def handle_admin_menu_command(
    message: Message, state: FSMContext, admin_telegram_id: int
) -> None:
    await state.clear()
    await send_admin_menu(message.bot, message.chat.id, state)


@router.message(Command("cancel"))
async def handle_admin_cancel(
    message: Message, state: FSMContext, admin_telegram_id: int
) -> None:
    await state.clear()
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})
    await message.answer(
        "Tindakan dibatalkan.\n\nKetik angka 1-5 atau tekan tombol menu.",
        reply_markup=main_menu_keyboard(),
    )


@router.callback_query(F.data == "adm:menu")
async def handle_admin_menu_callback(
    callback: CallbackQuery, state: FSMContext, admin_telegram_id: int
) -> None:
    await callback.answer()
    await state.clear()
    await replace_callback_screen(callback, _MENU_TEXT, main_menu_keyboard())
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})


@router.message(F.text == "Dashboard")
async def handle_admin_dashboard_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await state.clear()
    try:
        stats = await app.admin_service.get_stats(admin_telegram_id)
    except TelMatchError as exc:
        await message.answer(str(exc), reply_markup=back_menu_keyboard())
        return
    await message.answer(_dashboard_text(stats), reply_markup=back_menu_keyboard())


@router.message(F.text == "Verifikasi Campus Outfit")
async def handle_admin_verifikasi_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await state.clear()
    try:
        await verification.send_verification_queue_screen(
            message.bot, message.chat.id, app, admin_telegram_id, 0
        )
    except TelMatchError as exc:
        await message.answer(str(exc), reply_markup=back_menu_keyboard())


@router.message(F.text == "Laporan")
async def handle_admin_laporan_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await state.clear()
    try:
        await reports.send_reports_screen(
            message.bot, message.chat.id, app, admin_telegram_id, "open", 0
        )
    except TelMatchError as exc:
        await message.answer(str(exc), reply_markup=back_menu_keyboard())


@router.message(F.text == "Manajemen Pengguna")
async def handle_admin_usr_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
) -> None:
    await state.clear()
    await users.send_users_menu_screen(message.bot, message.chat.id)


@router.message(F.text == "Aktivitas Admin")
async def handle_admin_activity_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await state.clear()
    try:
        await activity.send_activity_screen(
            message.bot, message.chat.id, app, admin_telegram_id, 0
        )
    except TelMatchError as exc:
        await message.answer(str(exc), reply_markup=back_menu_keyboard())


@router.message(F.text == "Logout Admin")
async def handle_admin_logout_text(
    message: Message,
    state: FSMContext,
    admin_telegram_id: int,
    admin_auth: AdminAuthService,
) -> None:
    await admin_auth.logout(admin_telegram_id)
    await state.clear()
    await message.answer(
        "Logout berhasil. Sesi admin telah diakhiri.\n\n"
        "Kirim /login untuk masuk kembali.",
        reply_markup=remove_keyboard(),
    )


@router.callback_query(F.data == "adm:dashboard")
async def handle_admin_dashboard(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await state.clear()
    try:
        stats = await app.admin_service.get_stats(admin_telegram_id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await replace_callback_screen(
        callback, _dashboard_text(stats), back_menu_keyboard()
    )


@router.message(AdminMenuStates.main, F.text.regexp(r"^\d+$"))
async def handle_admin_menu_number(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    number = int((message.text or "").strip())
    if number not in range(1, 6):
        await message.answer("Pilihan tidak dikenal. Ketik angka 1-5 atau tekan tombol menu.")
        await send_admin_menu(message.bot, message.chat.id, state)
        return
    await state.clear()
    try:
        if number == 1:
            await _send_dashboard_screen(
                message.bot, message.chat.id, app, admin_telegram_id
            )
        elif number == 2:
            await verification.send_verification_queue_screen(
                message.bot, message.chat.id, app, admin_telegram_id, 0
            )
        elif number == 3:
            await reports.send_reports_screen(
                message.bot, message.chat.id, app, admin_telegram_id, "open", 0
            )
        elif number == 4:
            await users.send_users_menu_screen(message.bot, message.chat.id)
        else:
            await activity.send_activity_screen(
                message.bot, message.chat.id, app, admin_telegram_id, 0
            )
    except TelMatchError as exc:
        await send_screen(
            message.bot, message.chat.id, str(exc), back_menu_keyboard()
        )


@router.message(AdminMenuStates.main, ~F.text.startswith("/"))
async def handle_admin_menu_invalid(
    message: Message,
    state: FSMContext,
    admin_telegram_id: int,
) -> None:
    await message.answer("Pilihan tidak dikenal. Ketik angka 1-5 atau tekan tombol menu.")
    await send_admin_menu(message.bot, message.chat.id, state)
