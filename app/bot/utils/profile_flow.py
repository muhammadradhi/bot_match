"""Shared profile wizard steps, validation, and profile views."""

from __future__ import annotations

from typing import Any

from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State
from aiogram.types import ReplyKeyboardMarkup

from app.bot.container import AppServices
from app.bot.keyboards.common import profile_keyboard
from app.bot.keyboards.reply import wizard_step_keyboard
from app.bot.keyboards.wizard import (
    wizard_preview_keyboard,
    wizard_preview_nav_keyboard,
)
from app.bot.states.registration import MenuStates, ProfileWizardStates
from app.bot.utils.formatting import profile_caption
from app.bot.utils.notifications import send_profile_photo
from app.core.constants import (
    DESCRIPTION_MAX_LENGTH,
    NAME_MAX_LENGTH,
    NAME_MIN_LENGTH,
    PREFERENCE_LABELS,
    Gender,
)
from app.core.exceptions import ValidationError
from app.modules.profiles.schemas import ProfileInfo

STEP_ORDER = ["photo", "gender", "name", "year", "faculty", "description", "preference"]

DATA_KEYS: dict[str, str] = {
    "photo": "photo_file_id",
    "gender": "gender",
    "name": "name",
    "year": "academic_year",
    "faculty": "faculty",
    "description": "description",
    "preference": "preference",
}

STEP_STATES: dict[str, State] = {
    "photo": ProfileWizardStates.waiting_photo,
    "gender": ProfileWizardStates.waiting_gender,
    "name": ProfileWizardStates.waiting_name,
    "year": ProfileWizardStates.waiting_year,
    "faculty": ProfileWizardStates.waiting_faculty,
    "description": ProfileWizardStates.waiting_description,
    "preference": ProfileWizardStates.waiting_preference,
}

STEP_PROMPTS: dict[str, str] = {
    "photo": "Kirim foto profil kamu (satu foto).",
    "gender": "Pilih gender kamu:",
    "name": f"Kirim nama tampilan kamu ({NAME_MIN_LENGTH}-{NAME_MAX_LENGTH} karakter).",
    "year": "Pilih angkatan kamu:",
    "faculty": "Pilih fakultas kamu:",
    "description": (
        f"Kirim deskripsi singkat tentang kamu (maksimal {DESCRIPTION_MAX_LENGTH} karakter), "
        "atau tekan Lewati."
    ),
    "preference": "Pilih preferensi discovery kamu:",
}


def next_missing_step(data: dict[str, Any]) -> str | None:
    for step in STEP_ORDER:
        key = DATA_KEYS[step]
        if step == "description":
            # Optional: only considered complete when the key exists, even if
            # its value is None (explicitly skipped/cleared).
            if key not in data:
                return step
            continue
        value = data.get(key)
        if value is None or value == "":
            return step
    return None


def previous_step(step: str) -> str | None:
    index = STEP_ORDER.index(step)
    if index == 0:
        return None
    return STEP_ORDER[index - 1]


def profile_info_from_data(data: dict[str, Any]) -> ProfileInfo:
    description = data.get("description")
    return ProfileInfo(
        photo_file_id=str(data["photo_file_id"]),
        gender=str(data["gender"]),
        name=str(data["name"]),
        academic_year=int(data["academic_year"]),
        faculty=str(data["faculty"]),
        description=str(description) if description else None,
        preference=str(data["preference"]),
    )


def validate_step_value(step: str, raw: Any, app: AppServices) -> Any:
    if step == "photo":
        value = str(raw).strip()
        if not value or len(value) > 255:
            raise ValidationError("Foto profil tidak valid.")
        return value
    if step == "gender":
        value = str(raw).strip().upper()
        if value not in (Gender.M.value, Gender.F.value):
            raise ValidationError("Gender tidak valid.")
        return value
    if step == "name":
        value = " ".join(str(raw).split())
        if len(value) < NAME_MIN_LENGTH:
            raise ValidationError(f"Nama minimal {NAME_MIN_LENGTH} karakter.")
        if len(value) > NAME_MAX_LENGTH:
            raise ValidationError(f"Nama maksimal {NAME_MAX_LENGTH} karakter.")
        return value
    if step == "year":
        try:
            value = int(raw)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Angkatan tidak valid.") from exc
        if value not in app.settings.valid_academic_years():
            raise ValidationError("Angkatan tidak valid.")
        return value
    if step == "faculty":
        value = str(raw).strip()
        if value not in app.settings.faculties:
            raise ValidationError("Fakultas tidak valid.")
        return value
    if step == "description":
        value = "" if raw is None else str(raw).strip()
        if not value:
            return None
        if len(value) > DESCRIPTION_MAX_LENGTH:
            raise ValidationError(f"Deskripsi maksimal {DESCRIPTION_MAX_LENGTH} karakter.")
        return value
    if step == "preference":
        value = str(raw).strip().lower()
        if value not in PREFERENCE_LABELS:
            raise ValidationError("Preferensi tidak valid.")
        return value
    raise ValidationError("Langkah profil tidak dikenal.")


def build_step_reply_keyboard(
    step: str, app: AppServices, *, include_back: bool
) -> ReplyKeyboardMarkup:
    return wizard_step_keyboard(
        step,
        faculties=app.settings.faculties,
        years=app.settings.valid_academic_years(),
        include_back=include_back,
    )


async def prompt_step(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    app: AppServices,
    step: str,
) -> None:
    await state.set_state(STEP_STATES[step])
    await state.update_data(current_step=step)
    prev = previous_step(step)
    await bot.send_message(
        chat_id=chat_id,
        text=STEP_PROMPTS[step],
        reply_markup=build_step_reply_keyboard(step, app, include_back=prev is not None),
    )


async def show_preview(bot: Bot, chat_id: int, state: FSMContext, app: AppServices) -> None:
    data = await state.get_data()
    missing = next_missing_step(data)
    if missing is not None:
        await prompt_step(bot, chat_id, state, app, missing)
        return
    await state.set_state(ProfileWizardStates.preview)
    info = profile_info_from_data(data)
    await bot.send_message(
        chat_id=chat_id,
        text=(
            "<b>Ringkasan pilihan profil</b>\nPeriksa kembali data di bawah ini. "
            "Tekan Ubah Data jika ada yang perlu diperbaiki."
        ),
        reply_markup=wizard_preview_nav_keyboard(),
    )
    await send_profile_photo(
        bot,
        chat_id,
        info,
        caption=profile_caption(info, heading="<b>Preview Profil</b>"),
        reply_markup=wizard_preview_keyboard(),
    )


async def continue_wizard(bot: Bot, chat_id: int, state: FSMContext, app: AppServices) -> None:
    data = await state.get_data()
    missing = next_missing_step(data)
    if missing is not None:
        await prompt_step(bot, chat_id, state, app, missing)
        return
    await show_preview(bot, chat_id, state, app)


async def send_onboarding_photo_prompt(
    bot: Bot, chat_id: int, app: AppServices
) -> None:
    await bot.send_message(
        chat_id=chat_id,
        text=(
            "<b>Lengkapi Profil</b>\n\n"
            "Profil TelMatch memiliki tujuh data: Foto, Gender, Nama, Angkatan, "
            "Fakultas, Deskripsi (opsional), dan Preferensi.\n\n" + STEP_PROMPTS["photo"]
        ),
        reply_markup=build_step_reply_keyboard("photo", app, include_back=False),
    )


async def start_wizard(bot: Bot, chat_id: int, state: FSMContext, app: AppServices) -> None:
    await state.set_state(ProfileWizardStates.waiting_photo)
    await state.set_data({"current_step": "photo"})
    await send_onboarding_photo_prompt(bot, chat_id, app)


async def send_profile_view(
    bot: Bot,
    chat_id: int,
    user_id: int,
    app: AppServices,
    *,
    state: FSMContext | None = None,
) -> bool:
    profile = await app.profile_service.get_profile(user_id)
    if profile is None:
        return False
    if state is not None:
        await state.set_state(MenuStates.profile)
        await state.set_data({})
    info = ProfileInfo.from_profile(profile)
    await send_profile_photo(
        bot,
        chat_id,
        info,
        caption=profile_caption(info, heading="<b>Profil Kamu</b>"),
        reply_markup=profile_keyboard(),
    )
    return True


async def send_edit_menu(
    bot: Bot, chat_id: int, state: FSMContext | None = None
) -> None:
    from app.bot.keyboards.wizard import edit_menu_keyboard

    if state is not None:
        await state.set_state(MenuStates.profile_edit)
        await state.set_data({})
    await bot.send_message(
        chat_id=chat_id,
        text="<b>Edit Profil</b>\n\nPilih data yang ingin diubah:",
        reply_markup=edit_menu_keyboard(),
    )
