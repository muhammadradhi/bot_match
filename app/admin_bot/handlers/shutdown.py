"""Shutdown Announcement feature for the Admin Bot.

Admin can announce a planned Maintenance or Offline Mode shutdown to every
registered user (users.telegram_id) via the Public Bot token, with explicit
confirmation and a delivery report. A completed shutdown is automatically
recovered on the next startup.
"""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.admin_bot.keyboards import (
    admin_reply_keyboard,
    shutdown_confirm_keyboard,
    shutdown_type_keyboard,
)
from app.admin_bot.navigation import send_screen
from app.admin_bot.states import AdminMenuStates, AdminShutdownStates
from app.bot.container import AppServices
from app.core.constants import (
    ADMIN_MENU_SHUTDOWN_LABEL,
    SHUTDOWN_CONFIRM_LABEL,
    SHUTDOWN_TYPE_LABELS,
    WIZARD_CANCEL_LABEL,
)
from app.core.logging import get_logger

logger = get_logger(__name__)

router = Router(name="admin_shutdown")

_TYPE_BY_LABEL = {label: key for key, label in SHUTDOWN_TYPE_LABELS.items()}
_VALID_TYPE_LABELS = frozenset(SHUTDOWN_TYPE_LABELS.values())


async def _set_main(state: FSMContext) -> None:
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})


async def _send_main_menu(bot: Bot, chat_id: int) -> None:
    await send_screen(
        bot,
        chat_id,
        "<b>Panel Admin TelMatch</b>\n\nPilih fitur admin di bawah ini:",
        admin_reply_keyboard(),
    )


async def _send_type_selection(bot: Bot, chat_id: int, state: FSMContext) -> None:
    await state.set_state(AdminShutdownStates.menu)
    await state.set_data({})
    text = (
        "<b>Pengumuman Shutdown TelMatch</b>\n\n"
        "Pilih jenis pengumuman yang akan disiarkan ke seluruh pengguna:\n\n"
        f"• <b>{SHUTDOWN_TYPE_LABELS['maintenance']}</b> — pemeliharaan sementara.\n"
        f"• <b>{SHUTDOWN_TYPE_LABELS['offline_mode']}</b> — layanan tidak tersedia.\n\n"
        "Pilih salah satu di bawah ini, atau tekan Batal untuk membatalkan."
    )
    await send_screen(bot, chat_id, text, shutdown_type_keyboard())


def _preview_text(announcement_type: str) -> str:
    from app.core.constants import (
        shutdown_content_by_type,
        shutdown_title_by_type,
    )

    return (
        f"<b>Pratinjau: {shutdown_title_by_type(announcement_type)}</b>\n\n"
        f"{shutdown_content_by_type(announcement_type)}\n\n"
        "Pesan di atas akan dikirim ke seluruh pengguna yang terdaftar. "
        "Tekan Ya, Kirim Pengumuman untuk menyiarkan, atau Batal untuk membatalkan."
    )


@router.message(StateFilter(AdminMenuStates.main), F.text == ADMIN_MENU_SHUTDOWN_LABEL)
async def handle_shutdown_menu_text(message: Message, state: FSMContext) -> None:
    await _send_type_selection(message.bot, message.chat.id, state)


@router.message(AdminShutdownStates.menu, F.text.in_(_VALID_TYPE_LABELS))
async def handle_shutdown_type(message: Message, state: FSMContext) -> None:
    announcement_type = _TYPE_BY_LABEL[(message.text or "").strip()]
    await state.set_state(AdminShutdownStates.confirm)
    await state.set_data({"announcement_type": announcement_type})
    await send_screen(
        message.bot,
        message.chat.id,
        _preview_text(announcement_type),
        shutdown_confirm_keyboard(),
    )


@router.message(AdminShutdownStates.menu, F.text == WIZARD_CANCEL_LABEL)
async def handle_shutdown_cancel_from_menu(message: Message, state: FSMContext) -> None:
    await _set_main(state)
    await _send_main_menu(message.bot, message.chat.id)


@router.message(AdminShutdownStates.confirm, F.text == WIZARD_CANCEL_LABEL)
async def handle_shutdown_cancel_from_confirm(message: Message, state: FSMContext) -> None:
    await _set_main(state)
    await send_screen(
        message.bot,
        message.chat.id,
        "Pengumuman dibatalkan. Tidak ada pesan yang dikirim.",
        admin_reply_keyboard(),
    )


@router.message(AdminShutdownStates.confirm, F.text == SHUTDOWN_CONFIRM_LABEL)
async def handle_shutdown_confirm(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
) -> None:
    data = await state.get_data()
    announcement_type = data.get("announcement_type")
    if announcement_type not in _TYPE_BY_LABEL.values():
        await _set_main(state)
        await _send_main_menu(message.bot, message.chat.id)
        return

    try:
        announcement = await app.broadcast_service.create_announcement(
            admin_telegram_id, announcement_type
        )
        report = await app.broadcast_service.start_initial_broadcast(
            announcement.announcement_id, notifier_bot
        )
    except Exception:  # noqa: BLE001 - report the failure to the admin
        logger.exception("shutdown_broadcast_failed")
        await _set_main(state)
        await _send_main_menu(message.bot, message.chat.id)
        return

    await _set_main(state)
    await state.set_data({})
    type_label = SHUTDOWN_TYPE_LABELS.get(announcement_type, announcement_type)
    text = (
        f"<b>Laporan Pengumuman Shutdown</b>\n\n"
        f"Jenis: {type_label}\n"
        f"Total target: {report.total_targets}\n"
        f"Berhasil terkirim: {report.successful}\n"
        f"Gagal terkirim: {report.failed}\n"
        f"Status pemulihan: menunggu pemulihan otomatis saat startup.\n\n"
        "Server dapat dimatikan secara manual sekarang. Saat menyala kembali, "
        "pengumuman pemulihan akan dikirim secara otomatis sekali."
    )
    await send_screen(message.bot, message.chat.id, text, admin_reply_keyboard())


@router.message(
    StateFilter(AdminShutdownStates.menu, AdminShutdownStates.confirm),
    ~F.text.startswith("/"),
)
async def handle_shutdown_invalid_text(message: Message, state: FSMContext) -> None:
    current = await state.get_state()
    if current in {
        AdminShutdownStates.menu.state,
        AdminShutdownStates.confirm.state,
    }:
        await message.answer("Pilihan tidak dikenal. Pilih tombol yang tersedia atau tekan Batal.")
