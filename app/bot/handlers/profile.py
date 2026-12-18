"""Profile creation wizard and profile editing handlers."""

from __future__ import annotations

from typing import Any

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.container import AppServices
from app.bot.keyboards.wizard import edit_cancel_keyboard, edit_value_keyboard, wizard_pick_keyboard
from app.bot.states.registration import (
    ProfileEditStates,
    ProfileWizardStates,
)
from app.bot.utils.navigation import send_main_menu
from app.bot.utils.notifications import safe_delete_message
from app.bot.utils.profile_flow import (
    DATA_KEYS,
    STEP_ORDER,
    continue_wizard,
    next_missing_step,
    prompt_step,
    send_edit_menu,
    send_profile_view,
    show_preview,
    start_wizard,
    validate_step_value,
)
from app.core.constants import MAX_PHOTO_BYTES
from app.core.exceptions import ProfileNotFound, TelMatchError, ValidationError
from app.database.models import User

router = Router(name="profile")


def _payload_from_data(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "photo_file_id": data["photo_file_id"],
        "gender": data["gender"],
        "name": data["name"],
        "academic_year": int(data["academic_year"]),
        "faculty": data["faculty"],
        "description": data["description"],
        "preference": data["preference"],
    }


async def _delete_callback_message(callback: CallbackQuery) -> None:
    if isinstance(callback.message, Message):
        await safe_delete_message(callback.message)


def _extract_photo(message: Message, app: AppServices) -> str:
    if not message.photo:
        raise ValidationError("Kirim foto profil berupa gambar.")
    largest = message.photo[-1]
    if largest.file_size is not None and largest.file_size > MAX_PHOTO_BYTES:
        raise ValidationError("Ukuran foto maksimal 5 MB.")
    return validate_step_value("photo", largest.file_id, app)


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
        await _delete_callback_message(callback)
        await continue_wizard(callback.bot, callback.from_user.id, state, app)
        return

    if action == "goto" and len(data_parts) >= 3:
        step = data_parts[2]
        if step not in STEP_ORDER:
            await callback.answer("Data tidak dikenal.", show_alert=True)
            return
        await callback.answer()
        await _delete_callback_message(callback)
        await prompt_step(callback.bot, callback.from_user.id, state, app, step)
        return

    if action == "pick":
        await callback.answer()
        await _delete_callback_message(callback)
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
        await _delete_callback_message(callback)
        await show_preview(callback.bot, callback.from_user.id, state, app)
        return

    if action == "cancel":
        await state.clear()
        await callback.answer()
        await _delete_callback_message(callback)
        await callback.bot.send_message(callback.from_user.id, "Pembuatan profil dibatalkan.")
        await send_main_menu(callback.bot, callback.from_user.id, app, user)
        return

    if action == "confirm":
        data = await state.get_data()
        if next_missing_step(data) is not None:
            await callback.answer("Data profil belum lengkap.", show_alert=True)
            return
        try:
            await app.profile_service.create_profile(user.id, _payload_from_data(data))
        except ValidationError as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        except TelMatchError as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        await state.clear()
        await _delete_callback_message(callback)
        await callback.answer("Profil tersimpan.")
        await callback.bot.send_message(callback.from_user.id, "Profil kamu berhasil dibuat.")
        await send_main_menu(callback.bot, callback.from_user.id, app, user)
        return

    await callback.answer("Aksi tidak dikenal.", show_alert=True)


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


@router.message(ProfileWizardStates.waiting_name, F.text, ~F.text.startswith("/"))
async def handle_wizard_name(
    message: Message,
    state: FSMContext,
    app: AppServices,
) -> None:
    try:
        name = validate_step_value("name", message.text or "", app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await state.update_data({"name": name})
    await continue_wizard(message.bot, message.chat.id, state, app)


@router.message(ProfileWizardStates.waiting_description, F.text, ~F.text.startswith("/"))
async def handle_wizard_description(
    message: Message,
    state: FSMContext,
    app: AppServices,
) -> None:
    try:
        description = validate_step_value("description", message.text or "", app)
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await state.update_data({"description": description})
    await continue_wizard(message.bot, message.chat.id, state, app)


@router.message(ProfileWizardStates.waiting_photo)
async def handle_wizard_photo_invalid(message: Message) -> None:
    await message.answer("Kirim foto profil berupa gambar.")


@router.message(ProfileWizardStates.waiting_name)
async def handle_wizard_name_invalid(message: Message) -> None:
    await message.answer("Kirim nama dalam bentuk teks.")


@router.message(ProfileWizardStates.waiting_description)
async def handle_wizard_description_invalid(message: Message) -> None:
    await message.answer("Kirim deskripsi dalam bentuk teks.")


@router.callback_query(F.data == "menu:profile")
async def handle_profile_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    await callback.answer()
    await _delete_callback_message(callback)
    sent = await send_profile_view(callback.bot, callback.from_user.id, user.id, app)
    if not sent:
        await start_wizard(callback.bot, callback.from_user.id, state, app)


@router.callback_query(F.data == "profile:edit")
async def handle_profile_edit_menu(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    profile = await app.profile_service.get_profile(user.id)
    if profile is None:
        await callback.answer()
        await _delete_callback_message(callback)
        await start_wizard(callback.bot, callback.from_user.id, state, app)
        return
    await callback.answer()
    await _delete_callback_message(callback)
    await send_edit_menu(callback.bot, callback.from_user.id)


@router.callback_query(F.data.in_({"edit:photo", "edit:name", "edit:description"}))
async def handle_profile_edit_text_start(
    callback: CallbackQuery, state: FSMContext, app: AppServices
) -> None:
    action = (callback.data or "").split(":")[1]
    await state.set_data({})
    await callback.answer()
    await _delete_callback_message(callback)
    if action == "photo":
        await state.set_state(ProfileEditStates.waiting_photo)
        await callback.bot.send_message(
            callback.from_user.id,
            "Kirim foto profil baru.",
            reply_markup=edit_cancel_keyboard(),
        )
    elif action == "name":
        await state.set_state(ProfileEditStates.waiting_name)
        await callback.bot.send_message(
            callback.from_user.id,
            "Kirim nama tampilan baru (2-50 karakter).",
            reply_markup=edit_cancel_keyboard(),
        )
    else:
        await state.set_state(ProfileEditStates.waiting_description)
        await callback.bot.send_message(
            callback.from_user.id,
            "Kirim deskripsi baru (maksimal 500 karakter).",
            reply_markup=edit_cancel_keyboard(),
        )


@router.callback_query(F.data.in_({"edit:gender", "edit:year", "edit:faculty", "edit:preference"}))
async def handle_profile_edit_value_start(
    callback: CallbackQuery, user: User, app: AppServices
) -> None:
    field = (callback.data or "").split(":")[1]
    if await app.profile_service.get_profile(user.id) is None:
        await callback.answer("Profil belum dibuat.", show_alert=True)
        return
    await callback.answer()
    await _delete_callback_message(callback)
    labels = {
        "gender": "Pilih gender baru:",
        "year": "Pilih angkatan baru:",
        "faculty": "Pilih fakultas baru:",
        "preference": "Pilih preferensi baru:",
    }
    await callback.bot.send_message(
        callback.from_user.id,
        labels[field],
        reply_markup=edit_value_keyboard(
            field, app.settings.faculties, app.settings.valid_academic_years()
        ),
    )


@router.callback_query(F.data == "edit:cancel")
async def handle_edit_cancel(
    callback: CallbackQuery, state: FSMContext, user: User, app: AppServices
) -> None:
    await state.clear()
    await callback.answer()
    await _delete_callback_message(callback)
    await send_profile_view(callback.bot, callback.from_user.id, user.id, app)


@router.callback_query(F.data.startswith("editval:"))
async def handle_edit_value(callback: CallbackQuery, user: User, app: AppServices) -> None:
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
    await _delete_callback_message(callback)
    await send_profile_view(callback.bot, callback.from_user.id, user.id, app)


@router.message(ProfileEditStates.waiting_photo, F.photo)
async def handle_edit_photo(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    try:
        file_id = _extract_photo(message, app)
        await app.profile_service.update_profile(user.id, {"photo_file_id": file_id})
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    except TelMatchError as exc:
        await message.answer(str(exc))
        return
    await state.clear()
    await message.answer("Foto profil berhasil diperbarui.")
    await send_profile_view(message.bot, message.chat.id, user.id, app)


@router.message(ProfileEditStates.waiting_name, F.text, ~F.text.startswith("/"))
async def handle_edit_name(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    try:
        name = validate_step_value("name", message.text or "", app)
        await app.profile_service.update_profile(user.id, {"name": name})
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    except TelMatchError as exc:
        await message.answer(str(exc))
        return
    await state.clear()
    await message.answer("Nama berhasil diperbarui.")
    await send_profile_view(message.bot, message.chat.id, user.id, app)


@router.message(ProfileEditStates.waiting_description, F.text, ~F.text.startswith("/"))
async def handle_edit_description(
    message: Message, state: FSMContext, user: User, app: AppServices
) -> None:
    try:
        description = validate_step_value("description", message.text or "", app)
        await app.profile_service.update_profile(user.id, {"description": description})
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    except TelMatchError as exc:
        await message.answer(str(exc))
        return
    await state.clear()
    await message.answer("Deskripsi berhasil diperbarui.")
    await send_profile_view(message.bot, message.chat.id, user.id, app)


@router.message(ProfileEditStates.waiting_photo)
async def handle_edit_photo_invalid(message: Message) -> None:
    await message.answer("Kirim foto profil berupa gambar.")


@router.message(ProfileEditStates.waiting_name)
async def handle_edit_name_invalid(message: Message) -> None:
    await message.answer("Kirim nama dalam bentuk teks.")


@router.message(ProfileEditStates.waiting_description)
async def handle_edit_description_invalid(message: Message) -> None:
    await message.answer("Kirim deskripsi dalam bentuk teks.")
