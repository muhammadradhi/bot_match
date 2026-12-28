"""User feedback and contact-admin flow (Public Bot menu 8)."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.container import AppServices
from app.bot.keyboards.common import (
    feedback_category_keyboard,
    feedback_message_keyboard,
)
from app.bot.states.registration import FeedbackStates
from app.bot.utils.admin_notifications import notify_admins_new_feedback
from app.bot.utils.navigation import send_main_menu
from app.core.constants import (
    FEEDBACK_BACK_TO_MENU_LABEL,
    FEEDBACK_CATEGORY_LABELS,
    FEEDBACK_MESSAGE_MAX_LENGTH,
    WIZARD_CANCEL_LABEL,
)
from app.core.exceptions import RateLimitExceeded, TelMatchError, ValidationError
from app.core.logging import get_logger
from app.database.models import User

logger = get_logger(__name__)

router = Router(name="feedback")

_CATEGORY_BY_LABEL: dict[str, str] = {
    label: category for category, label in FEEDBACK_CATEGORY_LABELS.items()
}

_CATEGORY_PROMPT = (
    "<b>Hubungi Admin TelMatch</b>\n\n"
    "Ada kendala, menemukan bug, atau punya masukan untuk TelMatch?\n\n"
    "Pilih kategori laporan yang sesuai."
)

_MESSAGE_PROMPT = (
    "Ceritakan secara singkat laporan atau masukan kamu.\n\n"
    "Jelaskan apa yang terjadi agar tim TelMatch bisa membantu menindaklanjutinya."
)

_CONFIRMATION_TEXT = (
    "Laporan kamu berhasil dikirim!\n\n"
    "Terima kasih sudah membantu TelMatch menjadi lebih baik.\n\n"
    "Tim kami akan meninjau laporan tersebut."
)


async def start_feedback_flow(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
) -> None:
    await state.set_state(FeedbackStates.waiting_category)
    await state.set_data({})
    await bot.send_message(
        chat_id=chat_id,
        text=_CATEGORY_PROMPT,
        reply_markup=feedback_category_keyboard(),
    )


@router.message(FeedbackStates.waiting_category, F.text == FEEDBACK_BACK_TO_MENU_LABEL)
async def handle_feedback_back_to_menu(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(FeedbackStates.waiting_category, F.text == WIZARD_CANCEL_LABEL)
async def handle_feedback_cancel_from_category(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(FeedbackStates.waiting_category, F.text, ~F.text.startswith("/"))
async def handle_feedback_category_choice(
    message: Message,
    state: FSMContext,
) -> None:
    text = (message.text or "").strip()
    category = _CATEGORY_BY_LABEL.get(text)
    if category is None:
        await message.answer(
            "Silakan pilih kategori menggunakan tombol yang tersedia.",
            reply_markup=feedback_category_keyboard(),
        )
        return
    await state.set_state(FeedbackStates.waiting_message)
    await state.set_data({"category": category})
    await message.answer(
        _MESSAGE_PROMPT,
        reply_markup=feedback_message_keyboard(),
    )


@router.message(FeedbackStates.waiting_category)
async def handle_feedback_category_non_text(message: Message) -> None:
    await message.answer(
        "Silakan pilih kategori menggunakan tombol yang tersedia.",
        reply_markup=feedback_category_keyboard(),
    )


@router.message(FeedbackStates.waiting_message, F.text == WIZARD_CANCEL_LABEL)
async def handle_feedback_cancel_from_message(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    await message.answer("Pengiriman laporan dibatalkan.")
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(FeedbackStates.waiting_message, F.text, ~F.text.startswith("/"))
async def handle_feedback_message_submit(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
    admin_notifier_bot: Bot | None = None,
) -> None:
    data = await state.get_data()
    category = data.get("category")
    if not isinstance(category, str) or category not in FEEDBACK_CATEGORY_LABELS:
        await state.clear()
        await message.answer("Sesi laporan sudah berakhir. Silakan ulangi dari menu Hubungi Admin.")
        await send_main_menu(message.bot, message.chat.id, app, user, state=state)
        return

    raw_text = (message.text or "").strip()
    if not raw_text:
        await message.answer(
            "Deskripsi laporan tidak boleh kosong. Silakan ketik laporan kamu atau tekan Batal.",
            reply_markup=feedback_message_keyboard(),
        )
        return
    if len(raw_text) > FEEDBACK_MESSAGE_MAX_LENGTH:
        await message.answer(
            f"Pesan kamu terlalu panjang ({len(raw_text)} karakter). "
            f"Maksimal {FEEDBACK_MESSAGE_MAX_LENGTH} karakter. "
            "Silakan persingkat lalu kirim ulang, atau tekan Batal.",
            reply_markup=feedback_message_keyboard(),
        )
        return

    try:
        saved = await app.feedback_service.submit_feedback(user.id, category, raw_text)
    except ValidationError as exc:
        await message.answer(
            escape(str(exc), quote=False),
            reply_markup=feedback_message_keyboard(),
        )
        return
    except RateLimitExceeded as exc:
        await state.clear()
        await message.answer(escape(str(exc), quote=False))
        await send_main_menu(message.bot, message.chat.id, app, user, state=state)
        return
    except TelMatchError as exc:
        await state.clear()
        await message.answer(escape(str(exc), quote=False))
        await send_main_menu(message.bot, message.chat.id, app, user, state=state)
        return

    delivered, error_type = await notify_admins_new_feedback(
        admin_notifier_bot,
        app.settings.admin_telegram_ids,
        feedback=saved,
    )
    try:
        await app.feedback_service.record_notification_result(
            saved.feedback_id,
            delivered=delivered > 0,
            error_type=error_type,
        )
    except Exception:  # noqa: BLE001 - never drop confirmation for already-saved feedback
        logger.warning(
            "feedback_notification_status_update_failed",
            extra={"feedback_id": saved.feedback_id},
        )

    await state.clear()
    await message.answer(_CONFIRMATION_TEXT)
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(FeedbackStates.waiting_message)
async def handle_feedback_message_non_text(message: Message) -> None:
    await message.answer(
        "Silakan kirim laporan dalam bentuk teks (maksimal 2000 karakter), atau tekan Batal.",
        reply_markup=feedback_message_keyboard(),
    )
