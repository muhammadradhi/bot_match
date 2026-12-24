"""Discovery partner filter menu and reply-keyboard multi-selection."""

from __future__ import annotations

from html import escape
from typing import Any

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.handlers.discovery import send_next_candidate
from app.bot.keyboards.common import next_actions_keyboard
from app.bot.keyboards.discovery import filters_menu_keyboard
from app.bot.keyboards.reply import filter_keyboard, remove_keyboard
from app.bot.states.registration import DiscoveryFilterStates, MenuStates
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import (
    ALL_FACULTIES_LABEL,
    ALL_GENDERS_LABEL,
    ALL_PREFERENCES_LABEL,
    ALL_YEARS_LABEL,
    FILTER_BACK_LABEL,
    FILTER_DONE_LABEL,
    GENDER_FILTER_LABELS,
    GENDER_LABELS,
    MAIN_MENU_LABEL,
    PREFERENCE_LABELS,
)
from app.core.exceptions import TelMatchError
from app.database.models import User

router = Router(name="filters")

_CATEGORY_STATES = {
    "faculty": DiscoveryFilterStates.waiting_faculty,
    "year": DiscoveryFilterStates.waiting_year,
    "gender": DiscoveryFilterStates.waiting_gender,
    "preference": DiscoveryFilterStates.waiting_preference,
}
_STATE_CATEGORY = {state: category for category, state in _CATEGORY_STATES.items()}
_CATEGORY_FIELDS = {
    "faculty": "faculties",
    "year": "academic_years",
    "gender": "genders",
    "preference": "preferences",
}
_CATEGORY_ALL_LABELS = {
    "faculty": ALL_FACULTIES_LABEL,
    "year": ALL_YEARS_LABEL,
    "gender": ALL_GENDERS_LABEL,
    "preference": ALL_PREFERENCES_LABEL,
}
_CATEGORY_PROMPTS = {
    "faculty": "Pilih satu atau beberapa fakultas partner.",
    "year": "Pilih satu atau beberapa angkatan partner.",
    "gender": "Pilih satu atau beberapa gender partner.",
    "preference": "Pilih satu atau beberapa preferensi partner.",
}
_FILTER_MENU_CATEGORIES = {
    "1": "faculty",
    "2": "year",
    "3": "gender",
    "4": "preference",
}
_GENDER_FROM_TEXT = {
    **{label.lower(): code for code, label in GENDER_FILTER_LABELS.items()},
    **{label.lower(): code for code, label in GENDER_LABELS.items()},
    "m": "M",
    "f": "F",
}
_PREFERENCE_FROM_TEXT = {
    **{label.lower(): code for code, label in PREFERENCE_LABELS.items()},
    **{code: code for code in PREFERENCE_LABELS},
}


def _format_filters(view: Any) -> str:
    faculties = (
        ", ".join(escape(value, quote=False) for value in view.faculties)
        if view.faculties
        else ALL_FACULTIES_LABEL
    )
    years = (
        ", ".join(str(year) for year in view.academic_years)
        if view.academic_years
        else ALL_YEARS_LABEL
    )
    genders = (
        ", ".join(GENDER_LABELS.get(value, value) for value in view.genders)
        if view.genders
        else ALL_GENDERS_LABEL
    )
    preferences = (
        ", ".join(PREFERENCE_LABELS.get(value, value) for value in view.preferences)
        if view.preferences
        else ALL_PREFERENCES_LABEL
    )
    return (
        "<b>Filter Pencarian</b>\n\n"
        f"Fakultas: {faculties}\n"
        f"Angkatan: {years}\n"
        f"Gender: {genders}\n"
        f"Preferensi: {preferences}\n\n"
        "Filter disimpan dan dipakai saat mencari profil. Pilihan kosong berarti semua.\n\n"
        "Pilih nomor filter yang ingin diatur:\n"
        "1. Fakultas\n"
        "2. Angkatan\n"
        "3. Gender\n"
        "4. Preferensi"
    )


def _selection_text(category: str, values: list[Any]) -> str:
    if not values:
        return _CATEGORY_ALL_LABELS[category]
    if category == "faculty":
        return ", ".join(escape(str(value), quote=False) for value in values)
    if category == "year":
        return ", ".join(str(value) for value in values)
    if category == "gender":
        return ", ".join(GENDER_LABELS.get(str(value), str(value)) for value in values)
    return ", ".join(PREFERENCE_LABELS.get(str(value), str(value)) for value in values)


async def send_filters_summary(
    bot: Bot,
    chat_id: int,
    user: User,
    app: AppServices,
    *,
    state: FSMContext | None = None,
) -> bool:
    try:
        view = await app.discovery_service.get_filters(user.id)
    except TelMatchError as exc:
        if state is not None:
            await state.clear()
        await bot.send_message(
            chat_id, str(exc), reply_markup=next_actions_keyboard()
        )
        return False
    if state is not None:
        await state.set_state(MenuStates.filters)
        await state.set_data({})
    await bot.send_message(
        chat_id,
        _format_filters(view),
        reply_markup=filters_menu_keyboard(),
    )
    return True


def _current_values(view: Any, category: str) -> list[Any]:
    return list(getattr(view, _CATEGORY_FIELDS[category]))


def _parse_option(category: str, text: str, app: AppServices) -> tuple[bool, Any]:
    if text == _CATEGORY_ALL_LABELS[category]:
        return True, None
    if category == "faculty":
        value = text.strip()
        if value not in app.settings.faculties:
            raise ValueError
        return False, value
    if category == "year":
        year = int(text.strip())
        if year not in app.settings.valid_academic_years():
            raise ValueError
        return False, year
    if category == "gender":
        code = _GENDER_FROM_TEXT.get(text.strip().lower())
        if code is None:
            raise ValueError
        return False, code
    preference = _PREFERENCE_FROM_TEXT.get(text.strip().lower())
    if preference is None:
        raise ValueError
    return False, preference


@router.callback_query(F.data == "menu:filters")
async def handle_filters_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await callback.answer("Username Telegram wajib diatur terlebih dahulu.", show_alert=True)
        await send_username_required(callback.bot, callback.from_user.id)
        return
    try:
        view = await app.discovery_service.get_filters(user.id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await state.set_state(MenuStates.filters)
    await state.set_data({})
    await callback.bot.send_message(
        callback.from_user.id,
        _format_filters(view),
        reply_markup=filters_menu_keyboard(),
    )


@router.message(MenuStates.filters, F.text == MAIN_MENU_LABEL)
async def handle_filters_main_menu(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await send_main_menu(
        message.bot, message.chat.id, app, user, state=state
    )


@router.message(MenuStates.filters, F.text == FILTER_BACK_LABEL)
async def handle_filters_back_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    await message.answer(
        "Kembali ke filter pencarian.",
        reply_markup=remove_keyboard(),
    )
    await send_filters_summary(
        message.bot, message.chat.id, user, app, state=state
    )


@router.message(MenuStates.filters, F.text == "Mulai Cari")
async def handle_filters_start_filter(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    await message.answer("Memuat profil...", reply_markup=remove_keyboard())
    await send_next_candidate(message.bot, message.chat.id, user, app)


@router.message(MenuStates.filters, F.text == "Reset Filter")
async def handle_filters_reset_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    try:
        await app.discovery_service.reset_filters(user.id)
    except TelMatchError as exc:
        await message.answer(str(exc))
        return
    await message.answer(
        "Filter pencarian direset ke default.",
        reply_markup=remove_keyboard(),
    )
    await send_filters_summary(
        message.bot, message.chat.id, user, app, state=state
    )


@router.message(MenuStates.filters, F.text == "1")
async def handle_filter_faculty_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    category = "faculty"
    if category is None:
        await message.answer("Pilihan tidak dikenal.")
        return
    try:
        await app.discovery_service.get_filters(user.id)
    except TelMatchError as exc:
        await state.clear()
        await message.answer(str(exc), reply_markup=next_actions_keyboard())
        return
    await state.set_state(DiscoveryFilterStates.waiting_faculty)
    await state.set_data({"category": category})
    await message.answer(
        f"{_CATEGORY_PROMPTS[category]}\n"
        f"Tekan {FILTER_DONE_LABEL} jika selesai atau {FILTER_BACK_LABEL} untuk kembali.",
        reply_markup=filter_keyboard(
            category,
            faculties=app.settings.faculties,
            years=app.settings.valid_academic_years(),
        ),
    )


@router.message(MenuStates.filters, F.text == "2")
async def handle_filter_year_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    category = "year"
    try:
        await app.discovery_service.get_filters(user.id)
    except TelMatchError as exc:
        await state.clear()
        await message.answer(str(exc), reply_markup=next_actions_keyboard())
        return
    await state.set_state(DiscoveryFilterStates.waiting_year)
    await state.set_data({"category": category})
    await message.answer(
        f"{_CATEGORY_PROMPTS[category]}\n"
        f"Tekan {FILTER_DONE_LABEL} jika selesai atau {FILTER_BACK_LABEL} untuk kembali.",
        reply_markup=filter_keyboard(
            category,
            faculties=app.settings.faculties,
            years=app.settings.valid_academic_years(),
        ),
    )


@router.message(MenuStates.filters, F.text == "3")
async def handle_filter_gender_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    category = "gender"
    try:
        await app.discovery_service.get_filters(user.id)
    except TelMatchError as exc:
        await state.clear()
        await message.answer(str(exc), reply_markup=next_actions_keyboard())
        return
    await state.set_state(DiscoveryFilterStates.waiting_gender)
    await state.set_data({"category": category})
    await message.answer(
        f"{_CATEGORY_PROMPTS[category]}\n"
        f"Tekan {FILTER_DONE_LABEL} jika selesai atau {FILTER_BACK_LABEL} untuk kembali.",
        reply_markup=filter_keyboard(
            category,
            faculties=app.settings.faculties,
            years=app.settings.valid_academic_years(),
        ),
    )


@router.message(MenuStates.filters, F.text == "4")
async def handle_filter_preference_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    category = "preference"
    try:
        await app.discovery_service.get_filters(user.id)
    except TelMatchError as exc:
        await state.clear()
        await message.answer(str(exc), reply_markup=next_actions_keyboard())
        return
    await state.set_state(DiscoveryFilterStates.waiting_preference)
    await state.set_data({"category": category})
    await message.answer(
        f"{_CATEGORY_PROMPTS[category]}\n"
        f"Tekan {FILTER_DONE_LABEL} jika selesai atau {FILTER_BACK_LABEL} untuk kembali.",
        reply_markup=filter_keyboard(
            category,
            faculties=app.settings.faculties,
            years=app.settings.valid_academic_years(),
        ),
    )


@router.callback_query(F.data.startswith("menu:filters:cat:"))
async def handle_filter_category(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    category = (callback.data or "").split(":")[3]
    if category not in _CATEGORY_STATES:
        await callback.answer("Filter tidak dikenal.", show_alert=True)
        return
    try:
        await app.discovery_service.get_filters(user.id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await state.set_state(_CATEGORY_STATES[category])
    await state.set_data({"category": category})
    await callback.bot.send_message(
        callback.from_user.id,
        f"{_CATEGORY_PROMPTS[category]}\n"
        f"Tekan {FILTER_DONE_LABEL} jika selesai atau {FILTER_BACK_LABEL} untuk kembali.",
        reply_markup=filter_keyboard(
            category,
            faculties=app.settings.faculties,
            years=app.settings.valid_academic_years(),
        ),
    )


@router.callback_query(F.data == "filters:reset")
async def handle_filter_reset(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    try:
        await app.discovery_service.reset_filters(user.id)
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await state.clear()
    await callback.answer("Filter direset.")
    await callback.bot.send_message(
        callback.from_user.id,
        "Filter pencarian direset ke default.",
        reply_markup=remove_keyboard(),
    )
    await send_filters_summary(
        callback.bot, callback.from_user.id, user, app, state=state
    )


async def _close_filter_selection(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
    *,
    notice: str,
) -> None:
    await state.clear()
    await message.answer(notice, reply_markup=remove_keyboard())
    await send_filters_summary(
        message.bot, message.chat.id, user, app, state=state
    )


async def _handle_filter_text(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    category = _STATE_CATEGORY.get(await state.get_state())
    if category is None:
        await state.clear()
        await message.answer(
            "Sesi filter sudah berakhir. Buka menu Filter Pencarian lagi.",
            reply_markup=next_actions_keyboard(),
        )
        return
    text = (message.text or "").strip()
    if text == FILTER_BACK_LABEL:
        await _close_filter_selection(
            message, state, user, app, notice="Kembali ke filter pencarian."
        )
        return
    if text == FILTER_DONE_LABEL:
        await _close_filter_selection(
            message, state, user, app, notice="Filter pencarian disimpan."
        )
        return
    try:
        is_all, value = _parse_option(category, text, app)
    except (TypeError, ValueError):
        await message.answer(
            "Pilih pilihan yang tersedia pada tombol keyboard.",
            reply_markup=filter_keyboard(
                category,
                faculties=app.settings.faculties,
                years=app.settings.valid_academic_years(),
            ),
        )
        return

    try:
        view = await app.discovery_service.get_filters(user.id)
        values = _current_values(view, category)
        if is_all:
            values = []
        elif value in values:
            values = [item for item in values if item != value]
        else:
            values = [*values, value]
        updated = await app.discovery_service.update_filters(
            user.id, **{_CATEGORY_FIELDS[category]: values}
        )
    except TelMatchError as exc:
        await message.answer(
            str(exc),
            reply_markup=filter_keyboard(
                category,
                faculties=app.settings.faculties,
                years=app.settings.valid_academic_years(),
            ),
        )
        return

    selected = _selection_text(category, _current_values(updated, category))
    await message.answer(
        f"Pilihan filter diperbarui: {selected}.\n"
        f"Tekan {FILTER_DONE_LABEL} untuk selesai atau pilih lainnya.",
    )


@router.message(DiscoveryFilterStates.waiting_faculty, F.text)
async def handle_filter_faculty(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    await _handle_filter_text(message, state, user, app)


@router.message(DiscoveryFilterStates.waiting_year, F.text)
async def handle_filter_year(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    await _handle_filter_text(message, state, user, app)


@router.message(DiscoveryFilterStates.waiting_gender, F.text)
async def handle_filter_gender(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    await _handle_filter_text(message, state, user, app)


@router.message(DiscoveryFilterStates.waiting_preference, F.text)
async def handle_filter_preference(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    await _handle_filter_text(message, state, user, app)


@router.message(StateFilter(DiscoveryFilterStates))
async def handle_filter_invalid(
    message: Message, state: FSMContext, app: AppServices
) -> None:
    category = _STATE_CATEGORY.get(await state.get_state())
    if category is None:
        await state.clear()
        await message.answer(
            "Sesi filter sudah berakhir.",
            reply_markup=next_actions_keyboard(),
        )
        return
    await message.answer(
        "Gunakan tombol keyboard untuk memilih filter.",
        reply_markup=filter_keyboard(
            category,
            faculties=app.settings.faculties,
            years=app.settings.valid_academic_years(),
        ),
    )
