"""Manual Campus Outfit verification handlers for the Public Bot."""

from __future__ import annotations

import io
from datetime import UTC, datetime

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from app.bot.container import AppServices
from app.bot.keyboards.reply import (
    remove_keyboard,
    verification_consent_keyboard,
    verification_photo_keyboard,
)
from app.bot.states.registration import CampusOutfitVerificationStates
from app.bot.utils.admin_notifications import notify_admins_new_verification
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import (
    MAIN_MENU_LABEL,
    VERIFICATION_CHECK_STATUS_LABEL,
    VERIFICATION_RESUBMIT_LABEL,
    VERIFICATION_START_LABEL,
    VERIFICATION_STATUS_LABELS,
    VerificationStatus,
)
from app.core.exceptions import (
    TelMatchError,
    UserNotFound,
    ValidationError,
    VerificationPending,
    VerificationStorageError,
)
from app.core.logging import get_logger
from app.database.models import User

logger = get_logger(__name__)
router = Router(name="verification")

CONSENT_TEXT = (
    "<b>Verifikasi Campus Outfit TelMatch</b>\n\n"
    "TelMatch memverifikasi mahasiswa melalui foto Campus Outfit atau foto "
    "di lingkungan Telkom University yang diperiksa secara manual oleh admin.\n\n"
    "<b>Syarat foto:</b>\n"
    "1. Menggunakan seragam Telkom University berwarna merah atau putih, "
    "atau berfoto di lingkungan sekitar Telkom University.\n"
    "2. Melakukan pose peace \u270c\ufe0f.\n"
    "3. Jika menggunakan seragam, tulisan \u201cTelkom University\u201d pada "
    "seragam harus terlihat.\n"
    "4. Jika menggunakan foto lingkungan kampus, lokasi harus berada di "
    "sekitar area Telkom University.\n"
    "5. Wajah boleh terlihat atau ditutup.\n\n"
    "<b>Tujuan pengumpulan:</b> membantu admin memeriksa bahwa pengajuan berasal "
    "dari mahasiswa Telkom University. Pemeriksaan dilakukan manual; sistem tidak "
    "melakukan deteksi wajah, biometrik, atau validasi otomatis pose, seragam, "
    "maupun lokasi.\n\n"
    "<b>Yang dapat mengakses foto:</b> hanya admin moderasi yang berwenang melalui "
    "sistem pemeriksaan internal. Foto tidak pernah ditampilkan ke pengguna lain dan "
    "tidak disimpan di direktori publik.\n\n"
    "<b>Penyimpanan dan penghapusan:</b> foto disimpan sementara di penyimpanan "
    "privat hanya selama proses pemeriksaan. Setelah disetujui, ditolak, atau "
    "kedaluwarsa, salinan yang dikendalikan TelMatch dihapus. Ingat bahwa Telegram "
    "juga menyimpan riwayat chat; TelMatch tidak dapat menghapus salinan yang berada "
    "di infrastruktur Telegram.\n\n"
    "Foto bukan bukti definitif status mahasiswa aktif. Tekan <b>Saya Setuju</b> "
    "untuk melanjutkan."
)

PHOTO_INSTRUCTIONS = (
    "Kirim <b>foto Campus Outfit</b> kamu sebagai foto biasa (bukan dokumen).\n\n"
    "Kamu boleh menggunakan seragam Telkom University berwarna merah atau putih, "
    "atau berfoto di lingkungan sekitar Telkom University.\n\n"
    "Pastikan kamu melakukan pose peace \u270c\ufe0f. Jika menggunakan seragam, "
    "pastikan tulisan \u201cTelkom University\u201d terlihat. Jika menggunakan foto "
    "lingkungan kampus, pastikan lokasi di sekitar area Telkom University terlihat "
    "dengan jelas. Wajah boleh terlihat atau ditutup.\n\n"
    "Tekan Batal jika tidak ingin melanjutkan."
)


def _status_keyboard(status: str | None, *, include_menu: bool = False) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    if status in {None, VerificationStatus.REJECTED.value}:
        label = VERIFICATION_START_LABEL if status is None else VERIFICATION_RESUBMIT_LABEL
        rows.append([KeyboardButton(text=label)])
    elif status == VerificationStatus.PENDING_REVIEW.value:
        rows.append([KeyboardButton(text=VERIFICATION_CHECK_STATUS_LABEL)])
    elif status == VerificationStatus.APPROVED.value:
        rows.append([KeyboardButton(text=MAIN_MENU_LABEL)])
    if include_menu and status != VerificationStatus.APPROVED.value:
        rows.append([KeyboardButton(text=MAIN_MENU_LABEL)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih aksi verifikasi",
    )


def _format_datetime(value: datetime | None) -> str:
    if value is None:
        return "-"
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


async def send_verification_intro(
    bot: Bot, chat_id: int, state: FSMContext, app: AppServices
) -> None:
    await state.set_state(CampusOutfitVerificationStates.waiting_consent)
    await state.set_data({})
    await bot.send_message(
        chat_id=chat_id,
        text=CONSENT_TEXT,
        reply_markup=verification_consent_keyboard(),
    )


async def send_verification_status(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    *,
    include_menu: bool = True,
) -> None:
    if include_menu:
        await bot.send_message(
            chat_id=chat_id,
            text="Memuat status verifikasi.",
            reply_markup=remove_keyboard(),
        )
    status_view = await app.verification_service.get_status(user.id)
    if status_view is None or status_view.status is None:
        await bot.send_message(
            chat_id=chat_id,
            text=(
                "<b>Status Verifikasi</b>\n\n"
                "Kamu belum mengirim pengajuan verifikasi Campus Outfit."
            ),
            reply_markup=_status_keyboard(None, include_menu=include_menu),
        )
        return
    label = VERIFICATION_STATUS_LABELS.get(status_view.status, status_view.status)
    lines = [
        "<b>Status Verifikasi</b>",
        "",
        f"Status: <b>{label}</b>",
        f"Waktu pengajuan: {_format_datetime(status_view.submitted_at)}",
    ]
    if status_view.decided_at is not None:
        lines.append(f"Waktu keputusan: {_format_datetime(status_view.decided_at)}")
    if status_view.status == VerificationStatus.PENDING_REVIEW.value:
        lines.extend(
            [
                "",
                "Pengajuan Campus Outfit kamu sedang diperiksa oleh admin. Kamu akan "
                "dapat melanjutkan setelah pengajuan disetujui. Tekan Cek Status untuk "
                "memperbarui.",
            ]
        )
    elif status_view.status == VerificationStatus.REJECTED.value:
        lines.extend(
            [
                "",
                "Alasan penolakan: "
                + (status_view.rejection_reason or "Pengajuan tidak memenuhi ketentuan."),
                "",
                "Kamu dapat mengajukan ulang dengan mengirim foto Campus Outfit yang "
                "sesuai syarat.",
            ]
        )
    elif status_view.status == VerificationStatus.APPROVED.value:
        lines.extend(
            [
                "",
                "Verifikasi kamu telah disetujui. Kamu dapat melengkapi profil dan "
                "menggunakan fitur TelMatch.",
            ]
        )
    keyboard = (
        _status_keyboard(status_view.status, include_menu=include_menu) if include_menu else None
    )
    await bot.send_message(chat_id=chat_id, text="\n".join(lines), reply_markup=keyboard)


@router.message(CampusOutfitVerificationStates.waiting_consent)
async def handle_consent(message: Message, state: FSMContext, user: User, app: AppServices) -> None:
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    text = (message.text or "").strip().lower()
    if text == "saya setuju" or text == "setuju":
        await state.set_state(CampusOutfitVerificationStates.waiting_photo)
        await state.set_data({"campus_outfit_consent": True})
        await message.answer(PHOTO_INSTRUCTIONS, reply_markup=verification_photo_keyboard())
        return
    if text == "batal":
        await state.clear()
        await message.answer(
            "Verifikasi dibatalkan. Ketik /start untuk memulai lagi.",
            reply_markup=remove_keyboard(),
        )
        return
    await message.answer(
        "Tekan tombol Saya Setuju untuk memberikan persetujuan, atau Batal.",
        reply_markup=verification_consent_keyboard(),
    )


@router.message(CampusOutfitVerificationStates.waiting_photo)
async def handle_campus_outfit_photo(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
    admin_notifier_bot: Bot | None = None,
) -> None:
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    text = (message.text or "").strip().lower()
    if text == "batal":
        await state.clear()
        await message.answer(
            "Pengiriman foto Campus Outfit dibatalkan. Ketik /start untuk memulai lagi.",
            reply_markup=remove_keyboard(),
        )
        return
    if not message.photo:
        await message.answer(
            "Kirim foto Campus Outfit sebagai foto biasa (bukan dokumen atau teks).",
            reply_markup=verification_photo_keyboard(),
        )
        return

    largest = message.photo[-1]
    if (
        largest.file_size is not None
        and largest.file_size > app.settings.campus_outfit_max_photo_bytes
    ):
        await message.answer(
            "Ukuran foto Campus Outfit terlalu besar. Kirim foto yang lebih kecil.",
            reply_markup=verification_photo_keyboard(),
        )
        return

    data = await state.get_data()
    consent = bool(data.get("campus_outfit_consent"))
    if not consent:
        await state.clear()
        await message.answer(
            "Persetujuan diperlukan sebelum mengirim foto Campus Outfit. Ketik /start "
            "untuk memulai lagi.",
            reply_markup=remove_keyboard(),
        )
        return

    buffer = io.BytesIO()
    try:
        await message.bot.download(largest.file_id, destination=buffer)
    except TelegramAPIError:
        logger.warning("campus_outfit_photo_download_failed", extra={"user_id": user.id})
        await message.answer(
            "Foto Campus Outfit gagal diunduh oleh bot. Coba kirim ulang.",
            reply_markup=verification_photo_keyboard(),
        )
        return
    except Exception:  # noqa: BLE001 - never log evidence details
        logger.warning("campus_outfit_photo_download_failed", extra={"user_id": user.id})
        await message.answer(
            "Foto Campus Outfit gagal diproses. Coba kirim ulang.",
            reply_markup=verification_photo_keyboard(),
        )
        return

    try:
        status_view = await app.verification_service.submit_campus_outfit(
            user.id,
            buffer.getvalue(),
            consent=consent,
            now=datetime.now(UTC),
        )
    except VerificationPending as exc:
        await state.clear()
        await message.answer(str(exc), reply_markup=remove_keyboard())
        await send_verification_status(message.bot, message.chat.id, user, app)
        return
    except VerificationStorageError as exc:
        await message.answer(str(exc), reply_markup=verification_photo_keyboard())
        return
    except (ValidationError, UserNotFound, TelMatchError) as exc:
        await message.answer(str(exc), reply_markup=verification_photo_keyboard())
        return

    await notify_admins_new_verification(
        admin_notifier_bot,
        app.settings.admin_telegram_ids,
        verification_id=status_view.verification_id,
        telegram_id=user.telegram_id,
        submitted_at=status_view.submitted_at,
    )
    await state.clear()
    await message.answer(
        "Ringkasan: persetujuan diberikan, foto Campus Outfit diterima.",
        reply_markup=remove_keyboard(),
    )
    await message.answer(
        "<b>Pengajuan Campus Outfit sedang diperiksa</b>\n\n"
        "Status pengajuan kamu: <b>Sedang diperiksa</b>.\n"
        "Kamu akan mendapat notifikasi setelah admin memutuskan. Kamu juga dapat "
        "memeriksa status melalui menu /status.",
        reply_markup=_status_keyboard(VerificationStatus.PENDING_REVIEW.value),
    )


@router.message(Command("status"))
async def handle_status_command(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    if message.chat.type != "private":
        await message.answer("Gunakan bot ini melalui chat pribadi.")
        return
    await state.clear()
    await send_verification_status(message.bot, message.chat.id, user, app)


@router.callback_query(F.data == "verify:status")
async def handle_status_callback(callback: CallbackQuery, user: User, app: AppServices) -> None:
    await callback.answer()
    await send_verification_status(callback.bot, callback.from_user.id, user, app)


@router.callback_query(F.data.in_({"verify:start", "verify:restart"}))
async def handle_start_verification(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    if not has_valid_username(user.telegram_username):
        await callback.answer("Username Telegram wajib diatur terlebih dahulu.", show_alert=True)
        await send_username_required(callback.bot, callback.from_user.id)
        return
    status = await app.verification_service.get_status(user.id)
    if status is not None and status.status == VerificationStatus.PENDING_REVIEW.value:
        await callback.answer("Pengajuan kamu masih diperiksa.", show_alert=True)
        await send_verification_status(callback.bot, callback.from_user.id, user, app)
        return
    if status is not None and status.status == VerificationStatus.APPROVED.value:
        await callback.answer("Akun kamu sudah terverifikasi.", show_alert=True)
        return
    await callback.answer()
    await send_verification_intro(callback.bot, callback.from_user.id, state, app)
