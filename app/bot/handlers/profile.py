"""Profile creation wizard and profile editing handlers."""

from __future__ import annotations

from typing import Any

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.handlers.discovery import send_next_candidate
from app.bot.handlers.settings import show_settings
from app.bot.keyboards.reply import edit_step_keyboard, remove_keyboard
from app.bot.keyboards.wizard import (
    wizard_pick_keyboard,
)
from app.bot.states.registration import (
    MenuStates,
    ProfileEditStates,
    ProfileWizardStates,
)
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.profile_flow import (
    DATA_KEYS,
    STEP_ORDER,
    build_step_reply_keyboard,
    continue_wizard,
    next_missing_step,
    previous_step,
    prompt_step,
    send_edit_menu,
    send_profile_view,
    show_preview,
    start_wizard,
    validate_step_value,
)
from app.bot.utils.username_gate import has_valid_username, send_username_required
from app.core.constants import (
    BACK_TO_PREVIEW_LABEL,
    BACK_TO_PROFILE_LABEL,
    DESCRIPTION_CLEAR_LABEL,
    DESCRIPTION_SKIP_LABEL,
    EDIT_PROFILE_LABEL,
    EDIT_WIZARD_LABEL,
    GENDER_LABELS,
    MAIN_MENU_LABEL,
    MAX_PHOTO_BYTES,
    NAV_DISCOVER_LABEL,
    NAV_SETTINGS_LABEL,
    PREFERENCE_LABELS,
    PROFILE_FIELD_LABELS,
    WIZARD_BACK_LABEL,
    WIZARD_CANCEL_LABEL,
    WIZARD_SAVE_LABEL,
)
from app.core.exceptions import ProfileNotFound, TelMatchError, ValidationError
from app.database.models import User

router = Router(name="profile")

_GENDER_FROM_LABEL = {label.lower(): code for code, label in GENDER_LABELS.items()}
_PREFERENCE_FROM_LABEL = {label.lower(): code for code, label in PREFERENCE_LABELS.items()}
_EDIT_STATES = {
    "photo": ProfileEditStates.waiting_photo,
    "gender": ProfileEditStates.waiting_gender,
    "name": ProfileEditStates.waiting_name,
    "year": ProfileEditStates.waiting_year,
    "faculty": ProfileEditStates.waiting_faculty,
    "description": ProfileEditStates.waiting_description,
    "preference": ProfileEditStates.waiting_preference,
}
_EDIT_PROMPTS = {
    "photo": "Kirim foto profil baru.",
    "gender": "Pilih gender baru:",
    "name": "Kirim nama tampilan baru (2-50 karakter).",
    "year": "Pilih angkatan baru:",
    "faculty": "Pilih fakultas baru:",
    "description": "Kirim deskripsi baru (maksimal 500 karakter), atau tekan Hapus Deskripsi.",
    "preference": "Pilih preferensi baru:",
}
_FIELD_FROM_LABEL = {label: field for field, label in PROFILE_FIELD_LABELS.items()}
_EDIT_FIELDS = {
    "gender": "gender",
    "year": "academic_year",
    "faculty": "faculty",
    "preference": "preference",
}


def _payload_from_data(data: dict[str, Any]) -> dict[str, Any]:
    description = data.get("description")
    return {
        "photo_file_id": data["photo_file_id"],
        "gender": data["gender"],
        "name": data["name"],
        "academic_year": int(data["academic_year"]),
        "faculty": data["faculty"],
        "description": description if description else None,
        "preference": data["preference"],
    }


def _extract_photo(message: Message, app: AppServices) -> str:
    if not message.photo:
        raise ValidationError("Kirim foto profil berupa gambar.")
    largest = message.photo[-1]
    if largest.file_size is not None and largest.file_size > MAX_PHOTO_BYTES:
        raise ValidationError("Ukuran foto maksimal 5 MB.")
    return validate_step_value("photo", largest.file_id, app)


def _parse_gender(raw: str) -> str | None:
    value = raw.strip().lower()
    if value in {"m", "male", "laki-laki", "laki laki"}:
        return "M"
    if value in {"f", "female", "perempuan"}:
        return "F"
    return _GENDER_FROM_LABEL.get(value)


def _parse_preference(raw: str) -> str | None:
    value = raw.strip().lower()
    if value in PREFERENCE_LABELS:
        return value
    return _PREFERENCE_FROM_LABEL.get(value)


async def _cancel_wizard(
    bot, chat_id: int, state: FSMContext, app: AppServices, user: User
) -> None:
    await state.clear()
    await bot.send_message(
        chat_id=chat_id,
        text="Pembuatan profil dibatalkan.",
        reply_markup=remove_keyboard(),
    )
    await send_main_menu(bot, chat_id, app, user, state=state)


async def _save_wizard_profile(
    bot, chat_id: int, state: FSMContext, app: AppServices, user: User
) -> str | None:
    data = await state.get_data()
    if next_missing_step(data) is not None:
        return "Data profil belum lengkap."
    try:
        await app.profile_service.create_profile(user.id, _payload_from_data(data))
    except (ValidationError, TelMatchError) as exc:
        return str(exc)
    await state.clear()
    await bot.send_message(
        chat_id,
        "Profil kamu berhasil dibuat.",
        reply_markup=remove_keyboard(),
    )
    await send_main_menu(bot, chat_id, app, user, state=state)
    return None


async def _cancel_edit(bot, chat_id: int, state: FSMContext, user: User, app: AppServices) -> None:
    await state.clear()
    await bot.send_message(
        chat_id=chat_id,
        text="Edit profil dibatalkan.",
        reply_markup=remove_keyboard(),
    )
    await send_profile_view(bot, chat_id, user.id, app, state=state)


async def _prompt_edit_field(
    bot,
    chat_id: int,
    state: FSMContext,
    app: AppServices,
    field: str,
) -> None:
    await state.set_data({})
    await state.set_state(_EDIT_STATES[field])
    await bot.send_message(
        chat_id,
        _EDIT_PROMPTS[field],
        reply_markup=edit_step_keyboard(
            field,
            faculties=app.settings.faculties,
            years=app.settings.valid_academic_years(),
        ),
    )


@router.callback_query(F.data.startswith("wz:"))
async def handle_wizard_callback(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    data_parts = (callback.data or "").split(":")
    action = data_parts[1] if len(data_parts) > 1 else ""

    if action in {"gender", "year", "faculty", "pref"} and len(data_parts) >= 3:
        # Legacy callback support; normal wizard UX uses ReplyKeyboardMarkup.
        step = "preference" if action == "pref" else action
        raw: Any = data_parts[2]
        if action == "faculty":
            try:
                index = int(raw)
                raw = app.settings.faculties[index]
            except (ValueError, IndexError):
                await callback.answer("Fakultas tidak valid.", show_alert=True)
                return
        try:
            cleaned = validate_step_value(step, raw, app)
        except ValidationError as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        await state.update_data({DATA_KEYS[step]: cleaned})
        await callback.answer()
        await continue_wizard(callback.bot, callback.from_user.id, state, app)
        return

    if action == "goto" and len(data_parts) >= 3:
        step = data_parts[2]
        if step not in STEP_ORDER:
            await callback.answer("Data tidak dikenal.", show_alert=True)
            return
        await callback.answer()
        await prompt_step(callback.bot, callback.from_user.id, state, app, step)
        return

    if action == "pick":
        await callback.answer()
        await state.set_state(ProfileWizardStates.pick)
        await callback.bot.send_message(
            callback.from_user.id,
            "Pilih data yang ingin diubah:",
            reply_markup=wizard_pick_keyboard(),
        )
        return

    if action == "show_preview":
        data = await state.get_data()
        if next_missing_step(data) is not None:
            await callback.answer("Lengkapi data profil terlebih dahulu.", show_alert=True)
            return
        await callback.answer()
        await show_preview(callback.bot, callback.from_user.id, state, app)
        return

    if action == "cancel":
        await callback.answer()
        await _cancel_wizard(callback.bot, callback.from_user.id, state, app, user)
        return

    if action == "confirm":
        error = await _save_wizard_profile(
            callback.bot, callback.from_user.id, state, app, user
        )
        if error is not None:
            await callback.answer(error, show_alert=True)
            return
        await callback.answer("Profil tersimpan.")
        return

    await callback.answer("Aksi tidak dikenal.", show_alert=True)


async def _wizard_navigation(
    text: str,
    message: Message,
    state: FSMContext,
    app: AppServices,
    user: User,
    *,
    current_step: str,
) -> bool:
    if text == WIZARD_CANCEL_LABEL:
        await _cancel_wizard(message.bot, message.chat.id, state, app, user)
        return True
    if text == WIZARD_BACK_LABEL:
        prev = previous_step(current_step)
        if prev is None:
            await message.answer(
                "Tidak ada langkah sebelumnya.",
                reply_markup=build_step_reply_keyboard(
                    current_step, app, include_back=False
                ),
            )
            return True
        await prompt_step(message.bot, message.chat.id, state, app, prev)
        return True
    if text == MAIN_MENU_LABEL:
        await state.set_state(MenuStates.main)
        await state.set_data({})
        await send_main_menu(message.bot, message.chat.id, app, user, state=state)
        return True
    if text == NAV_DISCOVER_LABEL:
        await send_next_candidate(message.bot, message.chat.id, user, app, state=state)
        return True
    if text == NAV_SETTINGS_LABEL:
        await show_settings(message.bot, message.chat.id, user, app, state=state)
        return True
    return False


@router.message(ProfileWizardStates.waiting_photo, F.photo)
async def handle_wizard_photo(
    message: Message,
    state: FSMContext,
    app: AppServices,
) -> None:
    try:
        file_id = _extract_photo(message, app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await state.update_data({"photo_file_id": file_id})
    await continue_wizard(message.bot, message.chat.id, state, app)


@router.message(ProfileWizardStates.waiting_photo)
async def handle_wizard_photo_text(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if await _wizard_navigation(
        text, message, state, app, user, current_step="photo"
    ):
        return
    await message.answer("Kirim foto profil berupa gambar.")


@router.message(ProfileWizardStates.waiting_gender, F.text)
async def handle_wizard_gender(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if await _wizard_navigation(
        text, message, state, app, user, current_step="gender"
    ):
        return
    gender = _parse_gender(text)
    if gender is None:
        await message.answer(
            "Pilih gender menggunakan tombol Laki-laki atau Perempuan.",
            reply_markup=build_step_reply_keyboard(
                "gender",
                app,
                include_back=previous_step("gender") is not None,
            ),
        )
        return
    await state.update_data({"gender": gender})
    await continue_wizard(message.bot, message.chat.id, state, app)


@router.message(ProfileWizardStates.waiting_name, F.text)
async def handle_wizard_name(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if await _wizard_navigation(text, message, state, app, user, current_step="name"):
        return
    try:
        name = validate_step_value("name", text, app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await state.update_data({"name": name})
    await continue_wizard(message.bot, message.chat.id, state, app)


@router.message(ProfileWizardStates.waiting_year, F.text)
async def handle_wizard_year(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if await _wizard_navigation(text, message, state, app, user, current_step="year"):
        return
    try:
        year = validate_step_value("year", text, app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await state.update_data({"academic_year": year})
    await continue_wizard(message.bot, message.chat.id, state, app)


@router.message(ProfileWizardStates.waiting_faculty, F.text)
async def handle_wizard_faculty(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if await _wizard_navigation(text, message, state, app, user, current_step="faculty"):
        return
    try:
        faculty = validate_step_value("faculty", text, app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await state.update_data({"faculty": faculty})
    await continue_wizard(message.bot, message.chat.id, state, app)


@router.message(ProfileWizardStates.waiting_description, F.text)
async def handle_wizard_description(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if await _wizard_navigation(
        text, message, state, app, user, current_step="description"
    ):
        return
    if text == DESCRIPTION_SKIP_LABEL:
        await state.update_data({"description": None})
        await continue_wizard(message.bot, message.chat.id, state, app)
        return
    try:
        description = validate_step_value("description", text, app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await state.update_data({"description": description})
    await continue_wizard(message.bot, message.chat.id, state, app)


@router.message(ProfileWizardStates.waiting_preference, F.text)
async def handle_wizard_preference(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if await _wizard_navigation(
        text, message, state, app, user, current_step="preference"
    ):
        return
    preference = _parse_preference(text)
    if preference is None:
        await message.answer(
            "Pilih preferensi menggunakan tombol yang tersedia.",
            reply_markup=build_step_reply_keyboard(
                "preference",
                app,
                include_back=previous_step("preference") is not None,
            ),
        )
        return
    await state.update_data({"preference": preference})
    await continue_wizard(message.bot, message.chat.id, state, app)


@router.message(ProfileWizardStates.waiting_gender)
async def handle_wizard_gender_invalid(message: Message) -> None:
    await message.answer("Pilih gender menggunakan tombol yang tersedia.")


@router.message(ProfileWizardStates.waiting_name)
async def handle_wizard_name_invalid(message: Message) -> None:
    await message.answer("Kirim nama dalam bentuk teks.")


@router.message(ProfileWizardStates.waiting_year)
async def handle_wizard_year_invalid(message: Message) -> None:
    await message.answer("Pilih angkatan menggunakan tombol yang tersedia.")


@router.message(ProfileWizardStates.waiting_faculty)
async def handle_wizard_faculty_invalid(message: Message) -> None:
    await message.answer("Pilih fakultas menggunakan tombol yang tersedia.")


@router.message(ProfileWizardStates.waiting_description)
async def handle_wizard_description_invalid(message: Message) -> None:
    await message.answer("Kirim deskripsi dalam bentuk teks atau tekan Lewati.")


@router.message(ProfileWizardStates.waiting_preference)
async def handle_wizard_preference_invalid(message: Message) -> None:
    await message.answer("Pilih preferensi menggunakan tombol yang tersedia.")


@router.callback_query(F.data == "menu:profile")
async def handle_profile_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await callback.answer("Username Telegram wajib diatur terlebih dahulu.", show_alert=True)
        await send_username_required(callback.bot, callback.from_user.id)
        return
    await callback.answer()
    sent = await send_profile_view(
        callback.bot, callback.from_user.id, user.id, app, state=state
    )
    if not sent:
        await start_wizard(callback.bot, callback.from_user.id, state, app)


@router.callback_query(F.data == "profile:edit")
async def handle_profile_edit_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await callback.answer("Username Telegram wajib diatur terlebih dahulu.", show_alert=True)
        await send_username_required(callback.bot, callback.from_user.id)
        return
    profile = await app.profile_service.get_profile(user.id)
    if profile is None:
        await callback.answer()
        await start_wizard(callback.bot, callback.from_user.id, state, app)
        return
    await callback.answer()
    await send_edit_menu(callback.bot, callback.from_user.id, state=state)


@router.callback_query(F.data.in_({"edit:photo", "edit:name", "edit:description"}))
async def handle_profile_edit_text_start(
    callback: CallbackQuery, state: FSMContext, app: AppServices
) -> None:
    action = (callback.data or "").split(":")[1]
    await callback.answer()
    await _prompt_edit_field(
        callback.bot, callback.from_user.id, state, app, action
    )


@router.callback_query(F.data.in_({"edit:gender", "edit:year", "edit:faculty", "edit:preference"}))
async def handle_profile_edit_value_start(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    field = (callback.data or "").split(":")[1]
    if await app.profile_service.get_profile(user.id) is None:
        await callback.answer("Profil belum dibuat.", show_alert=True)
        return
    await callback.answer()
    await _prompt_edit_field(
        callback.bot, callback.from_user.id, state, app, field
    )


@router.callback_query(F.data == "edit:cancel")
async def handle_edit_cancel(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await callback.answer()
    await _cancel_edit(callback.bot, callback.from_user.id, state, user, app)


@router.callback_query(F.data.startswith("editval:"))
async def handle_edit_value(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    # Legacy inline edit support; normal edit UX uses ReplyKeyboardMarkup.
    parts = (callback.data or "").split(":")
    if len(parts) < 3:
        await callback.answer("Aksi tidak dikenal.", show_alert=True)
        return
    field = parts[1]
    raw_value: Any = parts[2]
    step_map = {"gender": "gender", "year": "year", "faculty": "faculty", "pref": "preference"}
    key_map = {
        "gender": "gender",
        "year": "academic_year",
        "faculty": "faculty",
        "pref": "preference",
    }
    if field not in step_map:
        await callback.answer("Aksi tidak dikenal.", show_alert=True)
        return
    step = step_map[field]
    if field == "faculty":
        try:
            raw_value = app.settings.faculties[int(raw_value)]
        except (ValueError, IndexError):
            await callback.answer("Fakultas tidak valid.", show_alert=True)
            return
    try:
        cleaned = validate_step_value(step, raw_value, app)
        await app.profile_service.update_profile(user.id, {key_map[field]: cleaned})
    except ValidationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    except ProfileNotFound:
        await callback.answer("Profil belum dibuat.", show_alert=True)
        return
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("Profil diperbarui.")
    await send_profile_view(
        callback.bot, callback.from_user.id, user.id, app, state=state
    )


async def _finish_edit(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
    field: str,
    value: Any,
    label: str,
) -> None:
    try:
        await app.profile_service.update_profile(user.id, {field: value})
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    except TelMatchError as exc:
        await message.answer(str(exc))
        return
    await state.clear()
    await message.answer(
        f"Ringkasan perubahan: {label}.",
        reply_markup=remove_keyboard(),
    )
    await send_profile_view(
        message.bot, message.chat.id, user.id, app, state=state
    )


@router.message(ProfileEditStates.waiting_photo, F.photo)
async def handle_edit_photo(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    try:
        file_id = _extract_photo(message, app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await _finish_edit(message, state, user, app, "photo_file_id", file_id, "Foto diperbarui")


@router.message(ProfileEditStates.waiting_photo)
async def handle_edit_photo_invalid(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if text == WIZARD_CANCEL_LABEL:
        await _cancel_edit(message.bot, message.chat.id, state, user, app)
        return
    await message.answer(
        "Kirim foto profil berupa gambar.",
        reply_markup=edit_step_keyboard(
            "photo",
            faculties=app.settings.faculties,
            years=app.settings.valid_academic_years(),
        ),
    )


@router.message(ProfileEditStates.waiting_name, F.text)
async def handle_edit_name(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if text == WIZARD_CANCEL_LABEL:
        await _cancel_edit(message.bot, message.chat.id, state, user, app)
        return
    try:
        name = validate_step_value("name", text, app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await _finish_edit(message, state, user, app, "name", name, f"Nama: {name}")


@router.message(ProfileEditStates.waiting_name)
async def handle_edit_name_invalid(message: Message) -> None:
    await message.answer("Kirim nama dalam bentuk teks.")


@router.message(ProfileEditStates.waiting_gender, F.text)
async def handle_edit_gender(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if text == WIZARD_CANCEL_LABEL:
        await _cancel_edit(message.bot, message.chat.id, state, user, app)
        return
    gender = _parse_gender(text)
    if gender is None:
        await message.answer("Pilih gender menggunakan tombol yang tersedia.")
        return
    await _finish_edit(
        message, state, user, app, "gender", gender, f"Gender: {GENDER_LABELS[gender]}"
    )


@router.message(ProfileEditStates.waiting_year, F.text)
async def handle_edit_year(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if text == WIZARD_CANCEL_LABEL:
        await _cancel_edit(message.bot, message.chat.id, state, user, app)
        return
    try:
        year = validate_step_value("year", text, app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await _finish_edit(
        message, state, user, app, "academic_year", year, f"Angkatan: {year}"
    )


@router.message(ProfileEditStates.waiting_faculty, F.text)
async def handle_edit_faculty(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if text == WIZARD_CANCEL_LABEL:
        await _cancel_edit(message.bot, message.chat.id, state, user, app)
        return
    try:
        faculty = validate_step_value("faculty", text, app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await _finish_edit(
        message, state, user, app, "faculty", faculty, f"Fakultas: {faculty}"
    )


@router.message(ProfileEditStates.waiting_preference, F.text)
async def handle_edit_preference(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if text == WIZARD_CANCEL_LABEL:
        await _cancel_edit(message.bot, message.chat.id, state, user, app)
        return
    preference = _parse_preference(text)
    if preference is None:
        await message.answer("Pilih preferensi menggunakan tombol yang tersedia.")
        return
    await _finish_edit(
        message,
        state,
        user,
        app,
        "preference",
        preference,
        f"Preferensi: {PREFERENCE_LABELS[preference]}",
    )


@router.message(ProfileEditStates.waiting_description, F.text)
async def handle_edit_description(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    text = (message.text or "").strip()
    if text == WIZARD_CANCEL_LABEL:
        await _cancel_edit(message.bot, message.chat.id, state, user, app)
        return
    if text == DESCRIPTION_CLEAR_LABEL:
        await _finish_edit(
            message, state, user, app, "description", None, "Deskripsi dihapus"
        )
        return
    try:
        description = validate_step_value("description", text, app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    label = f"Deskripsi: {description}" if description else "Deskripsi dihapus"
    await _finish_edit(
        message, state, user, app, "description", description, label
    )


@router.message(ProfileEditStates.waiting_description)
async def handle_edit_description_invalid(message: Message) -> None:
    await message.answer("Kirim deskripsi dalam bentuk teks atau tekan Hapus Deskripsi.")


@router.message(ProfileEditStates.waiting_gender)
async def handle_edit_gender_invalid(message: Message) -> None:
    await message.answer("Pilih gender menggunakan tombol yang tersedia.")


@router.message(ProfileEditStates.waiting_year)
async def handle_edit_year_invalid(message: Message) -> None:
    await message.answer("Pilih angkatan menggunakan tombol yang tersedia.")


@router.message(ProfileEditStates.waiting_faculty)
async def handle_edit_faculty_invalid(message: Message) -> None:
    await message.answer("Pilih fakultas menggunakan tombol yang tersedia.")


@router.message(ProfileEditStates.waiting_preference)
async def handle_edit_preference_invalid(message: Message) -> None:
    await message.answer("Pilih preferensi menggunakan tombol yang tersedia.")


@router.message(ProfileWizardStates.preview, F.text == WIZARD_SAVE_LABEL)
async def handle_wizard_preview_save(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    error = await _save_wizard_profile(
        message.bot, message.chat.id, state, app, user
    )
    if error is not None:
        await message.answer(error)


@router.message(ProfileWizardStates.preview, F.text == EDIT_WIZARD_LABEL)
async def handle_wizard_preview_edit(
    message: Message,
    state: FSMContext,
) -> None:
    await state.set_state(ProfileWizardStates.pick)
    await message.answer(
        "Pilih data yang ingin diubah:",
        reply_markup=wizard_pick_keyboard(),
    )


@router.message(ProfileWizardStates.preview, F.text == WIZARD_CANCEL_LABEL)
async def handle_wizard_preview_cancel(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await _cancel_wizard(message.bot, message.chat.id, state, app, user)


@router.message(ProfileWizardStates.pick, F.text == BACK_TO_PREVIEW_LABEL)
async def handle_wizard_pick_back(
    message: Message,
    state: FSMContext,
    app: AppServices,
) -> None:
    await show_preview(message.bot, message.chat.id, state, app)


@router.message(ProfileWizardStates.pick, F.text == WIZARD_CANCEL_LABEL)
async def handle_wizard_pick_cancel(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await _cancel_wizard(message.bot, message.chat.id, state, app, user)


@router.message(
    ProfileWizardStates.pick, F.text.in_(tuple(PROFILE_FIELD_LABELS.values()))
)
async def handle_wizard_pick_field(
    message: Message,
    state: FSMContext,
    app: AppServices,
) -> None:
    field = _FIELD_FROM_LABEL[(message.text or "").strip()]
    await prompt_step(message.bot, message.chat.id, state, app, field)


@router.message(MenuStates.profile, F.text == "1")
async def handle_profile_edit_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if await app.profile_service.get_profile(user.id) is None:
        await start_wizard(message.bot, message.chat.id, state, app)
        return
    await send_edit_menu(message.bot, message.chat.id, state=state)


@router.message(MenuStates.profile, F.text == "2")
async def handle_profile_discover_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    await send_next_candidate(message.bot, message.chat.id, user, app, state=state)


@router.message(MenuStates.profile, F.text == "3")
async def handle_profile_menu_number(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.set_state(MenuStates.main)
    await state.set_data({})
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(MenuStates.profile, F.text == EDIT_PROFILE_LABEL)
async def handle_profile_edit_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if await app.profile_service.get_profile(user.id) is None:
        await start_wizard(message.bot, message.chat.id, state, app)
        return
    await send_edit_menu(message.bot, message.chat.id, state=state)


@router.message(MenuStates.profile_edit, F.text == BACK_TO_PROFILE_LABEL)
async def handle_profile_edit_back(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    shown = await send_profile_view(
        message.bot, message.chat.id, user.id, app, state=state
    )
    if not shown:
        await start_wizard(message.bot, message.chat.id, state, app)


@router.message(
    MenuStates.profile_edit, F.text.in_(tuple(PROFILE_FIELD_LABELS.values()))
)
async def handle_profile_edit_field_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if await app.profile_service.get_profile(user.id) is None:
        await start_wizard(message.bot, message.chat.id, state, app)
        return
    field = _FIELD_FROM_LABEL[(message.text or "").strip()]
    await _prompt_edit_field(message.bot, message.chat.id, state, app, field)


@router.message(MenuStates.profile, F.text == MAIN_MENU_LABEL)
async def handle_profile_main_menu_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.set_state(MenuStates.main)
    await state.set_data({})
    await send_main_menu(message.bot, message.chat.id, app, user, state=state)


@router.message(MenuStates.profile, F.text == NAV_DISCOVER_LABEL)
async def handle_profile_discover_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    await send_next_candidate(message.bot, message.chat.id, user, app, state=state)


@router.message(MenuStates.profile, F.text == NAV_SETTINGS_LABEL)
async def handle_profile_settings_label(
    message: Message,
    state: FSMContext,
    user: User,
    app: AppServices,
) -> None:
    await state.clear()
    if not has_valid_username(user.telegram_username):
        await state.clear()
        await send_username_required(message.bot, message.chat.id)
        return
    await show_settings(message.bot, message.chat.id, user, app, state=state)
