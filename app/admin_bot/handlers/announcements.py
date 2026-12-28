"""General (text-only) announcement creation and history for the Admin Bot.

All broadcasts are performed via the Public Bot passed in by the caller
(``notifier_bot``). Announcement content is never parsed: previews, reports,
and history detail use plain-text sends (``parse_mode=None``).
"""

from __future__ import annotations

from uuid import uuid4

from aiogram import Bot, F, Router
from aiogram.enums import ContentType
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.admin_bot.formatting import format_datetime_wib
from app.admin_bot.keyboards import (
    admin_reply_keyboard,
    announcement_detail_keyboard,
    announcement_history_keyboard,
    announcement_input_keyboard,
    announcement_menu_keyboard,
    announcement_preview_keyboard,
)
from app.admin_bot.navigation import send_plain_screen
from app.admin_bot.states import AdminAnnouncementStates, AdminMenuStates
from app.bot.container import AppServices
from app.core.constants import (
    ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL,
    ADMIN_ANNOUNCEMENT_BACK_PENGUMUMAN_LABEL,
    ADMIN_ANNOUNCEMENT_CANCEL_LABEL,
    ADMIN_ANNOUNCEMENT_CREATE_LABEL,
    ADMIN_ANNOUNCEMENT_EDIT_LABEL,
    ADMIN_ANNOUNCEMENT_HISTORY_LABEL,
    ADMIN_ANNOUNCEMENT_SEND_LABEL,
    ADMIN_BACK_TO_MENU_LABEL,
    ADMIN_NEXT_LABEL,
    ADMIN_PREV_LABEL,
    GENERAL_ANNOUNCEMENT_MAX_LENGTH,
    GENERAL_ANNOUNCEMENT_STATUS_LABELS,
    WIZARD_CANCEL_LABEL,
)
from app.core.exceptions import TelMatchError, ValidationError
from app.core.logging import get_logger
from app.modules.announcements.schemas import (
    GeneralAnnouncementFailure,
    GeneralAnnouncementReport,
    GeneralAnnouncementView,
)
from app.modules.announcements.service import validate_announcement_content

logger = get_logger(__name__)

router = Router(name="admin_announcements")

_PAGE_SIZE = 5
_MAX_FAILURE_LINES = 5
_BACK_TO_MAIN_LABELS = (ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL, ADMIN_BACK_TO_MENU_LABEL)


async def _set_main(state: FSMContext) -> None:
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})


async def _send_main_menu(bot: Bot, chat_id: int, state: FSMContext) -> None:
    from app.admin_bot.handlers.menu import send_admin_menu

    await send_admin_menu(bot, chat_id, state)


def _status_label(status: str) -> str:
    return GENERAL_ANNOUNCEMENT_STATUS_LABELS.get(status, status)


def _report_from_view(
    view: GeneralAnnouncementView,
    failures: list[GeneralAnnouncementFailure],
) -> GeneralAnnouncementReport:
    return GeneralAnnouncementReport(
        announcement_id=view.announcement_id,
        content=view.content,
        status=view.status,
        total_targets=view.total_targets,
        successful=view.successful,
        failed=view.failed,
        admin_telegram_id=view.admin_telegram_id,
        created_at=view.created_at,
        started_at=view.started_at,
        completed_at=view.completed_at,
        failures=failures,
    )


def _failure_lines(
    failures: list[GeneralAnnouncementFailure],
    total_failed: int,
) -> list[str]:
    shown = failures[:_MAX_FAILURE_LINES]
    lines = ["Contoh kegagalan:"]
    for failure in shown:
        reason = failure.error_reason or "UnknownError"
        lines.append(f"- {failure.telegram_id}: {reason}")
    remaining = max(0, total_failed - len(shown))
    if remaining > 0:
        lines.append(f"... dan {remaining} penerima lainnya.")
    return lines


def _menu_text(recipient_count: int) -> str:
    return (
        "Pengumuman Umum TelMatch\n\n"
        "Kirim pengumuman berupa teks ke seluruh pengguna terdaftar melalui Public Bot.\n\n"
        f"Total target saat ini: {recipient_count} pengguna\n\n"
        f"• {ADMIN_ANNOUNCEMENT_CREATE_LABEL} — tulis, pratinjau, lalu kirim.\n"
        f"• {ADMIN_ANNOUNCEMENT_HISTORY_LABEL} — lihat status dan hasil pengiriman.\n\n"
        "Ketentuan:\n"
        f"• Hanya teks, maksimal {GENERAL_ANNOUNCEMENT_MAX_LENGTH} karakter. "
        "Baris baru dan emoji didukung.\n"
        "• Tidak ada media, jadwal, atau pengiriman ulang otomatis.\n"
        "• Pengumuman baru dikirim setelah Anda menekan "
        f"{ADMIN_ANNOUNCEMENT_SEND_LABEL}."
    )


def _preview_text(content: str, recipient_count: int) -> str:
    return (
        "Pratinjau Pengumuman Umum\n\n"
        "Isi pesan (akan dikirim persis seperti di bawah ini):\n"
        "----------------------------------------\n"
        f"{content}\n"
        "----------------------------------------\n\n"
        f"Total target: {recipient_count} pengguna terdaftar.\n\n"
        f"Tekan {ADMIN_ANNOUNCEMENT_SEND_LABEL} untuk mengirim sekarang, "
        f"{ADMIN_ANNOUNCEMENT_EDIT_LABEL} untuk mengubah teks, atau "
        f"{ADMIN_ANNOUNCEMENT_CANCEL_LABEL} untuk membatalkan."
    )


def _report_text(report: GeneralAnnouncementReport) -> str:
    lines = [
        "Laporan Pengumuman Umum",
        "",
        f"ID pengumuman: #{report.announcement_id}",
        f"Status: {_status_label(report.status)}",
        f"Total target: {report.total_targets}",
        f"Berhasil terkirim: {report.successful}",
        f"Gagal terkirim: {report.failed}",
        f"Dibuat: {format_datetime_wib(report.created_at)}",
    ]
    if report.started_at is not None:
        lines.append(f"Mulai diproses: {format_datetime_wib(report.started_at)}")
    if report.completed_at is not None:
        lines.append(f"Selesai diproses: {format_datetime_wib(report.completed_at)}")
    lines.extend(["", "Isi pengumuman:", report.content])
    if report.failed > 0:
        lines.append("")
        lines.extend(_failure_lines(report.failures, report.failed))
    return "\n".join(lines)


def _history_text(
    items: list[GeneralAnnouncementView],
    *,
    page: int,
    total: int,
) -> str:
    lines = ["Riwayat Pengumuman Umum", ""]
    if not items:
        lines.append("Belum ada pengumuman yang dibuat.")
    else:
        for index, item in enumerate(items, start=1):
            snippet = " ".join(item.content.split())
            if len(snippet) > 70:
                snippet = snippet[:67] + "..."
            lines.append(
                f"{index}. #{item.announcement_id} — {_status_label(item.status)} • "
                f"{item.successful}/{item.total_targets} terkirim • {item.failed} gagal"
            )
            lines.append(f"   Dibuat: {format_datetime_wib(item.created_at)}")
            lines.append(f"   Isi: {snippet}")
    lines.extend(["", f"Halaman {page + 1} • Total: {total}"])
    return "\n".join(lines)


def _detail_text(
    view: GeneralAnnouncementView,
    failures: list[GeneralAnnouncementFailure],
) -> str:
    lines = [
        "Detail Pengumuman Umum",
        "",
        f"ID pengumuman: #{view.announcement_id}",
        f"Status: {_status_label(view.status)}",
        f"Total target: {view.total_targets}",
        f"Berhasil terkirim: {view.successful}",
        f"Gagal terkirim: {view.failed}",
        f"Dibuat: {format_datetime_wib(view.created_at)}",
    ]
    if view.started_at is not None:
        lines.append(f"Mulai diproses: {format_datetime_wib(view.started_at)}")
    if view.completed_at is not None:
        lines.append(f"Selesai diproses: {format_datetime_wib(view.completed_at)}")
    lines.extend(["", "Isi pengumuman:", view.content])
    if view.failed > 0:
        lines.append("")
        lines.extend(_failure_lines(failures, view.failed))
    return "\n".join(lines)


async def send_announcement_menu(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    admin_telegram_id: int,
    state: FSMContext | None = None,
    *,
    notice: str | None = None,
) -> None:
    count = await app.general_announcement_service.count_recipients(admin_telegram_id)
    if state is not None:
        await state.set_state(AdminAnnouncementStates.menu)
        await state.set_data({})
    text = _menu_text(count)
    if notice:
        text = f"{notice}\n\n{text}"
    await send_plain_screen(bot, chat_id, text, announcement_menu_keyboard())


def _current_history_keyboard(data: dict[str, object]):
    ids = data.get("announcement_ids", [])
    page = data.get("page", 0)
    has_next = bool(data.get("has_next", False))
    count = len(ids) if isinstance(ids, list) else 0
    page_int = page if isinstance(page, int) and page >= 0 else 0
    return announcement_history_keyboard(
        count,
        has_prev=page_int > 0,
        has_next=has_next,
    )


async def send_history_screen(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    admin_telegram_id: int,
    page: int = 0,
    *,
    state: FSMContext | None = None,
) -> None:
    total = await app.general_announcement_service.count_announcements(admin_telegram_id)
    if total <= 0:
        page = 0
        items: list[GeneralAnnouncementView] = []
    else:
        page = max(0, min(page, (total - 1) // _PAGE_SIZE))
        items = await app.general_announcement_service.list_announcements(
            admin_telegram_id,
            limit=_PAGE_SIZE,
            offset=page * _PAGE_SIZE,
        )
    has_next = page * _PAGE_SIZE + len(items) < total
    if state is not None:
        await state.set_state(AdminAnnouncementStates.history_list)
        await state.set_data(
            {
                "page": page,
                "announcement_ids": [item.announcement_id for item in items],
                "has_next": has_next,
            }
        )
    keyboard = announcement_history_keyboard(
        len(items),
        has_prev=page > 0,
        has_next=has_next,
    )
    await send_plain_screen(
        bot,
        chat_id,
        _history_text(items, page=page, total=total),
        keyboard,
    )


async def _send_preview(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    admin_telegram_id: int,
    content: str,
) -> None:
    count = await app.general_announcement_service.count_recipients(admin_telegram_id)
    await send_plain_screen(
        bot,
        chat_id,
        _preview_text(content, count),
        announcement_preview_keyboard(),
    )


async def _send_detail(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    admin_telegram_id: int,
    announcement_id: int,
) -> str | None:
    try:
        view = await app.general_announcement_service.get_announcement(
            admin_telegram_id, announcement_id
        )
        if view is None:
            return "Pengumuman tidak ditemukan."
        failures = await app.general_announcement_service.list_failures(
            admin_telegram_id, announcement_id, limit=_MAX_FAILURE_LINES
        )
    except TelMatchError as exc:
        return str(exc)
    await send_plain_screen(
        bot,
        chat_id,
        _detail_text(view, failures),
        announcement_detail_keyboard(),
    )
    return None


# ------------------------------------------------------------------- handlers


@router.message(
    StateFilter(AdminAnnouncementStates.menu),
    F.text == ADMIN_ANNOUNCEMENT_CREATE_LABEL,
)
async def handle_announcement_create(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    try:
        count = await app.general_announcement_service.count_recipients(admin_telegram_id)
    except TelMatchError as exc:
        await send_plain_screen(
            message.bot, message.chat.id, str(exc), announcement_menu_keyboard()
        )
        return
    if count <= 0:
        await send_plain_screen(
            message.bot,
            message.chat.id,
            "Belum ada pengguna terdaftar yang dapat menerima pengumuman.",
            announcement_menu_keyboard(),
        )
        return
    await state.set_state(AdminAnnouncementStates.waiting_content)
    await state.set_data({})
    await send_plain_screen(
        message.bot,
        message.chat.id,
        "Kirim isi pengumuman berupa teks biasa.\n\n"
        f"Panjang maksimal {GENERAL_ANNOUNCEMENT_MAX_LENGTH} karakter. "
        "Baris baru dan emoji didukung. Pesan tidak akan dikirim sebelum Anda "
        "meninjau pratinjau dan menekan Kirim Sekarang.",
        announcement_input_keyboard(),
    )


@router.message(
    StateFilter(AdminAnnouncementStates.menu),
    F.text == ADMIN_ANNOUNCEMENT_HISTORY_LABEL,
)
async def handle_announcement_history(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    try:
        await send_history_screen(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            0,
            state=state,
        )
    except TelMatchError as exc:
        await send_plain_screen(
            message.bot, message.chat.id, str(exc), announcement_menu_keyboard()
        )


@router.message(
    StateFilter(AdminAnnouncementStates.waiting_content),
    F.text,
    ~F.text.startswith("/"),
)
async def handle_announcement_content(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    label = (message.text or "").strip()
    if label == WIZARD_CANCEL_LABEL:
        await send_announcement_menu(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            state,
            notice="Pembuatan pengumuman dibatalkan. Tidak ada pesan yang dikirim.",
        )
        return
    if label in _BACK_TO_MAIN_LABELS:
        await _set_main(state)
        await _send_main_menu(message.bot, message.chat.id, state)
        return
    content = message.text or ""
    try:
        validate_announcement_content(content)
    except ValidationError as exc:
        await send_plain_screen(
            message.bot,
            message.chat.id,
            str(exc),
            announcement_input_keyboard(),
        )
        return
    await state.set_state(AdminAnnouncementStates.preview)
    await state.set_data({"content": content, "request_token": uuid4().hex})
    try:
        await _send_preview(message.bot, message.chat.id, app, admin_telegram_id, content)
    except TelMatchError as exc:
        await send_plain_screen(
            message.bot, message.chat.id, str(exc), announcement_input_keyboard()
        )


@router.message(
    StateFilter(AdminAnnouncementStates.waiting_content),
    F.content_type != ContentType.TEXT,
)
async def handle_announcement_non_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await send_plain_screen(
        message.bot,
        message.chat.id,
        "Isi pengumuman harus berupa teks biasa. Kirim ulang sebagai pesan teks "
        f"atau tekan {WIZARD_CANCEL_LABEL}.",
        announcement_input_keyboard(),
    )


@router.message(
    StateFilter(AdminAnnouncementStates.preview),
    F.text == ADMIN_ANNOUNCEMENT_EDIT_LABEL,
)
async def handle_announcement_edit(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await state.set_state(AdminAnnouncementStates.waiting_content)
    await state.set_data({})
    await send_plain_screen(
        message.bot,
        message.chat.id,
        "Kirim teks pengumuman yang baru. Pratinjau sebelumnya dibuang dan "
        "belum ada pesan yang dikirim.",
        announcement_input_keyboard(),
    )


@router.message(
    StateFilter(AdminAnnouncementStates.preview),
    F.text == ADMIN_ANNOUNCEMENT_CANCEL_LABEL,
)
async def handle_announcement_cancel(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    await send_announcement_menu(
        message.bot,
        message.chat.id,
        app,
        admin_telegram_id,
        state,
        notice="Pengumuman dibatalkan. Tidak ada pesan yang dikirim.",
    )


@router.message(
    StateFilter(AdminAnnouncementStates.preview),
    F.text == ADMIN_ANNOUNCEMENT_SEND_LABEL,
)
async def handle_announcement_confirm(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
    notifier_bot: Bot,
) -> None:
    data = await state.get_data()
    content = data.get("content")
    request_token = data.get("request_token")
    if not isinstance(content, str) or not isinstance(request_token, str):
        await _set_main(state)
        await send_plain_screen(
            message.bot,
            message.chat.id,
            "Sesi pratinjau tidak valid. Silakan buat pengumuman kembali.",
            admin_reply_keyboard(),
        )
        return

    try:
        created = await app.general_announcement_service.create_announcement(
            admin_telegram_id,
            content,
            request_token=request_token,
        )
        if created.status != "pending":
            view = await app.general_announcement_service.get_announcement(
                admin_telegram_id, created.announcement_id
            )
            failures = await app.general_announcement_service.list_failures(
                admin_telegram_id, created.announcement_id, limit=_MAX_FAILURE_LINES
            )
            if view is None:
                raise ValidationError("Pengumuman tidak ditemukan.")
            report = _report_from_view(view, failures)
        else:
            report = await app.general_announcement_service.start_broadcast(
                created.announcement_id,
                notifier_bot,
                admin_telegram_id=admin_telegram_id,
            )
    except TelMatchError as exc:
        await _set_main(state)
        await send_plain_screen(message.bot, message.chat.id, str(exc), admin_reply_keyboard())
        return
    except Exception:  # noqa: BLE001 - do not leak internals to Telegram user
        logger.exception(
            "general_announcement_confirm_failed",
            extra={"admin_telegram_id": admin_telegram_id},
        )
        await _set_main(state)
        await send_plain_screen(
            message.bot,
            message.chat.id,
            "Terjadi kesalahan saat memproses pengumuman. Periksa riwayat pengumuman.",
            admin_reply_keyboard(),
        )
        return

    await _set_main(state)
    await send_plain_screen(
        message.bot,
        message.chat.id,
        _report_text(report),
        admin_reply_keyboard(),
    )


@router.message(
    StateFilter(AdminAnnouncementStates.history_list),
    F.text.regexp(r"^\d+$"),
)
async def handle_history_number(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    data = await state.get_data()
    ids = data.get("announcement_ids", [])
    page = data.get("page", 0)
    if not isinstance(page, int) or page < 0:
        page = 0
    number = int((message.text or "").strip())
    if not isinstance(ids, list) or not 1 <= number <= len(ids):
        await send_plain_screen(
            message.bot,
            message.chat.id,
            "Pilihan tidak dikenal. Pilih nomor pengumuman yang tersedia.",
            _current_history_keyboard(data),
        )
        return
    announcement_id = ids[number - 1]
    if not isinstance(announcement_id, int):
        await message.answer("Pengumuman ini sudah tidak tersedia.")
        return
    error = await _send_detail(
        message.bot, message.chat.id, app, admin_telegram_id, announcement_id
    )
    if error is not None:
        await send_plain_screen(message.bot, message.chat.id, error, announcement_detail_keyboard())
        return
    await state.set_state(AdminAnnouncementStates.history_detail)
    await state.set_data({"page": page, "announcement_id": announcement_id})


@router.message(StateFilter(AdminAnnouncementStates.history_list), F.text == ADMIN_PREV_LABEL)
async def handle_history_prev(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    data = await state.get_data()
    page = data.get("page", 0)
    if not isinstance(page, int) or page < 0:
        page = 0
    try:
        await send_history_screen(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            max(0, page - 1),
            state=state,
        )
    except TelMatchError as exc:
        await send_plain_screen(
            message.bot,
            message.chat.id,
            str(exc),
            _current_history_keyboard(data),
        )


@router.message(StateFilter(AdminAnnouncementStates.history_list), F.text == ADMIN_NEXT_LABEL)
async def handle_history_next(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    data = await state.get_data()
    page = data.get("page", 0)
    if not isinstance(page, int) or page < 0:
        page = 0
    try:
        await send_history_screen(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            page + 1,
            state=state,
        )
    except TelMatchError as exc:
        await send_plain_screen(
            message.bot,
            message.chat.id,
            str(exc),
            _current_history_keyboard(data),
        )


@router.message(
    StateFilter(AdminAnnouncementStates.history_list, AdminAnnouncementStates.history_detail),
    F.text == ADMIN_ANNOUNCEMENT_BACK_PENGUMUMAN_LABEL,
)
async def handle_announcement_back_to_menu(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    try:
        await send_announcement_menu(message.bot, message.chat.id, app, admin_telegram_id, state)
    except TelMatchError as exc:
        await send_plain_screen(
            message.bot, message.chat.id, str(exc), announcement_menu_keyboard()
        )


@router.message(
    StateFilter(
        AdminAnnouncementStates.menu,
        AdminAnnouncementStates.waiting_content,
        AdminAnnouncementStates.preview,
        AdminAnnouncementStates.history_list,
        AdminAnnouncementStates.history_detail,
    ),
    F.text.in_(set(_BACK_TO_MAIN_LABELS)),
)
async def handle_announcement_back_to_main(
    message: Message,
    state: FSMContext,
) -> None:
    await _set_main(state)
    await _send_main_menu(message.bot, message.chat.id, state)


@router.message(
    StateFilter(AdminAnnouncementStates.history_detail),
    ~(F.text.is_not(None) & F.text.startswith("/")),
)
async def handle_history_detail_invalid(
    message: Message,
    state: FSMContext,
) -> None:
    await send_plain_screen(
        message.bot,
        message.chat.id,
        "Pilihan tidak dikenal. Gunakan tombol yang tersedia.",
        announcement_detail_keyboard(),
    )


@router.message(
    StateFilter(AdminAnnouncementStates.history_list),
    ~(F.text.is_not(None) & F.text.startswith("/")),
)
async def handle_history_list_invalid(
    message: Message,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    await send_plain_screen(
        message.bot,
        message.chat.id,
        "Pilihan tidak dikenal. Pilih nomor pengumuman yang tersedia atau gunakan tombol navigasi.",
        _current_history_keyboard(data),
    )


@router.message(
    StateFilter(AdminAnnouncementStates.preview),
    ~(F.text.is_not(None) & F.text.startswith("/")),
)
async def handle_preview_invalid(
    message: Message,
    state: FSMContext,
) -> None:
    await send_plain_screen(
        message.bot,
        message.chat.id,
        "Pilihan tidak dikenal. Gunakan tombol Kirim Sekarang, Edit Pesan, "
        "Batalkan, atau Kembali ke Menu Utama.",
        announcement_preview_keyboard(),
    )
