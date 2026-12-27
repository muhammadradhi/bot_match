"""User reporting flow."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.keyboards.common import main_menu_keyboard, next_actions_keyboard
from app.bot.keyboards.discovery import (
    report_categories_keyboard,
    report_description_keyboard,
)
from app.bot.states.registration import MenuStates, ReportStates
from app.bot.utils.navigation import send_main_menu
from app.core.constants import REPORT_CATEGORY_LABELS
from app.core.exceptions import TelMatchError, ValidationError
from app.database.models import User

router = Router(name="reports")


def report_category_prompt() -> str:
    lines = ["Pilih alasan laporan:"]
    for index, label in enumerate(REPORT_CATEGORY_LABELS.values(), start=1):
        lines.append(f"{index}. {label}")
    return "\n".join(lines)


async def _finish_report(
    bot,
    chat_id: int,
    user: User,
    app: AppServices,
    target_id: int,
    category: str,
    description: str | None,
    state: FSMContext,
) -> bool:
    try:
        await app.moderation_service.report_user(user.id, target_id, category, description)
    except ValidationError as exc:
        await bot.send_message(chat_id, str(exc), reply_markup=next_actions_keyboard())
        return False
    except TelMatchError as exc:
        await state.clear()
        await bot.send_message(chat_id, str(exc), reply_markup=next_actions_keyboard())
        return False
    await state.clear()
    await state.set_state(MenuStates.main)
    await state.set_data({})
    await bot.send_message(
        chat_id,
        "Laporan kamu telah dikirim dan akan ditinjau oleh tim moderasi.\n\n"
        "Ketik angka 1-7 atau tekan tombol untuk melanjutkan.",
        reply_markup=main_menu_keyboard(),
    )
    return True


@router.callback_query(F.data.startswith("rep:cat:"))
async def handle_report_category(
    callback: CallbackQuery, state: FSMContext, app: AppServices
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) < 4:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    try:
        target_id = int(parts[2])
    except ValueError:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    category = parts[3]
    if category not in REPORT_CATEGORY_LABELS:
        await callback.answer("Kategori tidak valid.", show_alert=True)
        return
    await state.set_state(ReportStates.waiting_description)
    await state.set_data({"target_id": target_id, "category": category})
    await callback.answer()
    await callback.bot.send_message(
        callback.from_user.id,
        "Alasan laporan dipilih.\n\n"
        "Kirim penjelasan singkat (opsional), atau tekan Lewati.",
        reply_markup=report_description_keyboard(),
    )


@router.message(ReportStates.waiting_category, F.text, ~F.text.startswith("/"))
async def handle_report_category_text(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    data = await state.get_data()
    target_id = data.get("target_id")
    if not isinstance(target_id, int):
        await state.clear()
        await message.answer(
            "Sesi laporan sudah berakhir. Silakan mulai lagi dari discovery.",
            reply_markup=next_actions_keyboard(),
        )
        return
    text = (message.text or "").strip()
    if text == "Menu Utama":
        await send_main_menu(
            message.bot, message.chat.id, app, user, state=state
        )
        return
    if text == "Batal":
        await state.clear()
        await state.set_state(MenuStates.main)
        await state.set_data({})
        await message.answer(
            "Laporan dibatalkan.\n\n"
            "Ketik angka 1-7 atau tekan tombol untuk melanjutkan.",
            reply_markup=main_menu_keyboard(),
        )
        return
    categories = list(REPORT_CATEGORY_LABELS)
    if text.isdigit():
        number = int(text)
        if 1 <= number <= len(categories):
            category = categories[number - 1]
            await state.set_state(ReportStates.waiting_description)
            await state.set_data(
                {"target_id": target_id, "category": category}
            )
            await message.answer(
                "Alasan laporan dipilih.\n\n"
                "Kirim penjelasan singkat (opsional), atau tekan Lewati.",
                reply_markup=report_description_keyboard(),
            )
            return
    await message.answer(
        "Pilihan tidak dikenal. Ketik angka 1-5 atau tekan tombol."
    )
    await message.answer(
        report_category_prompt(),
        reply_markup=report_categories_keyboard(target_id),
    )


@router.callback_query(F.data == "rep:skip")
async def handle_report_skip(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    data = await state.get_data()
    target_id = data.get("target_id")
    category = data.get("category")
    if target_id is None or category is None:
        await callback.answer("Sesi laporan sudah berakhir.", show_alert=True)
        return
    await callback.answer()
    await _finish_report(
        callback.bot,
        callback.from_user.id,
        user,
        app,
        int(target_id),
        str(category),
        None,
        state,
    )


@router.callback_query(F.data == "rep:cancel")
async def handle_report_cancel(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    await state.set_state(MenuStates.main)
    await state.set_data({})
    await callback.answer()
    await callback.bot.send_message(
        callback.from_user.id,
        "Laporan dibatalkan.\n\n"
        "Ketik angka 1-7 atau tekan tombol untuk melanjutkan.",
        reply_markup=main_menu_keyboard(),
    )


@router.message(ReportStates.waiting_description, F.text == "Lewati")
async def handle_report_skip_text(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    data = await state.get_data()
    target_id = data.get("target_id")
    category = data.get("category")
    if target_id is None or category is None:
        await state.clear()
        await message.answer(
            "Sesi laporan sudah berakhir. Silakan mulai lagi dari discovery.",
            reply_markup=next_actions_keyboard(),
        )
        return
    await _finish_report(
        message.bot,
        message.chat.id,
        user,
        app,
        int(target_id),
        str(category),
        None,
        state,
    )


@router.message(ReportStates.waiting_description, F.text == "Batal")
async def handle_report_cancel_text(
    message: Message, state: FSMContext
) -> None:
    await state.clear()
    await state.set_state(MenuStates.main)
    await state.set_data({})
    await message.answer(
        "Laporan dibatalkan.\n\n"
        "Ketik angka 1-7 atau tekan tombol untuk melanjutkan.",
        reply_markup=main_menu_keyboard(),
    )


@router.message(ReportStates.waiting_description, F.text, ~F.text.startswith("/"))
async def handle_report_description(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    data = await state.get_data()
    target_id = data.get("target_id")
    category = data.get("category")
    if target_id is None or category is None:
        await state.clear()
        await message.answer(
            "Sesi laporan sudah berakhir. Silakan mulai lagi dari discovery.",
            reply_markup=next_actions_keyboard(),
        )
        return
    ok = await _finish_report(
        message.bot,
        message.chat.id,
        user,
        app,
        int(target_id),
        str(category),
        message.text,
        state,
    )
    if not ok:
        return


@router.message(ReportStates.waiting_description)
async def handle_report_description_invalid(message: Message) -> None:
    await message.answer(
        "Kirim penjelasan dalam bentuk teks atau tekan tombol Lewati.",
        reply_markup=report_description_keyboard(),
    )
