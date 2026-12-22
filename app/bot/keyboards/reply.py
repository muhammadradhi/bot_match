"""ReplyKeyboardMarkup builders for choices that must appear as user messages.

Inline keyboards remain in use for callbacks (Love/Pass/Love + Note, reports,
preview actions, match actions, and navigation) while selections that Telegram
should display as a normal outgoing message use these reply keyboards.
"""

from __future__ import annotations

from collections.abc import Sequence

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove

from app.core.constants import (
    ALL_FACULTIES_LABEL,
    ALL_GENDERS_LABEL,
    ALL_PREFERENCES_LABEL,
    ALL_YEARS_LABEL,
    DESCRIPTION_CLEAR_LABEL,
    DESCRIPTION_SKIP_LABEL,
    FILTER_BACK_LABEL,
    FILTER_DONE_LABEL,
    GENDER_FILTER_LABELS,
    GENDER_LABELS,
    POST_DELETE_CREATE_LABEL,
    POST_DELETE_LATER_LABEL,
    PREFERENCE_LABELS,
    WIZARD_BACK_LABEL,
    WIZARD_CANCEL_LABEL,
)


def _rows(labels: Sequence[str], per_row: int) -> list[list[KeyboardButton]]:
    return [
        [KeyboardButton(text=label) for label in labels[index : index + per_row]]
        for index in range(0, len(labels), per_row)
    ]


def remove_keyboard() -> ReplyKeyboardRemove:
    return ReplyKeyboardRemove()


def _navigation_row(*, include_back: bool) -> list[KeyboardButton]:
    buttons: list[KeyboardButton] = []
    if include_back:
        buttons.append(KeyboardButton(text=WIZARD_BACK_LABEL))
    buttons.append(KeyboardButton(text=WIZARD_CANCEL_LABEL))
    return buttons


def wizard_step_keyboard(
    step: str,
    *,
    faculties: Sequence[str],
    years: Sequence[int],
    include_back: bool = True,
) -> ReplyKeyboardMarkup:
    if step == "gender":
        rows = [
            [
                KeyboardButton(text=GENDER_LABELS["M"]),
                KeyboardButton(text=GENDER_LABELS["F"]),
            ]
        ]
    elif step == "year":
        rows = _rows([str(year) for year in years], 4)
    elif step == "faculty":
        rows = _rows(list(faculties), 1)
    elif step == "description":
        rows = [[KeyboardButton(text=DESCRIPTION_SKIP_LABEL)]]
    elif step == "preference":
        rows = [
            [KeyboardButton(text=label) for label in PREFERENCE_LABELS.values()]
        ]
    else:
        rows = []
    rows.append(_navigation_row(include_back=include_back))
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Gunakan tombol di bawah",
    )


def edit_step_keyboard(
    step: str,
    *,
    faculties: Sequence[str],
    years: Sequence[int],
) -> ReplyKeyboardMarkup:
    if step == "gender":
        rows = [
            [
                KeyboardButton(text=GENDER_LABELS["M"]),
                KeyboardButton(text=GENDER_LABELS["F"]),
            ]
        ]
    elif step == "year":
        rows = _rows([str(year) for year in years], 4)
    elif step == "faculty":
        rows = _rows(list(faculties), 1)
    elif step == "description":
        rows = [
            [KeyboardButton(text=DESCRIPTION_CLEAR_LABEL)],
            [KeyboardButton(text=WIZARD_CANCEL_LABEL)],
        ]
        return ReplyKeyboardMarkup(
            keyboard=rows,
            resize_keyboard=True,
            one_time_keyboard=False,
            input_field_placeholder="Ketik deskripsi baru atau hapus",
        )
    elif step == "preference":
        rows = [
            [KeyboardButton(text=label) for label in PREFERENCE_LABELS.values()]
        ]
    else:
        rows = []
    rows.append([KeyboardButton(text=WIZARD_CANCEL_LABEL)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Gunakan tombol di bawah",
    )


def verification_consent_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Saya Setuju")],
            [KeyboardButton(text="Batal")],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Beri persetujuan untuk melanjutkan",
    )


def verification_photo_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Batal")]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Kirim foto Campus Outfit",
    )


def filter_keyboard(
    category: str,
    *,
    faculties: Sequence[str],
    years: Sequence[int],
) -> ReplyKeyboardMarkup:
    if category == "faculty":
        rows = _rows(list(faculties), 1)
        rows.append([KeyboardButton(text=ALL_FACULTIES_LABEL)])
    elif category == "year":
        rows = _rows([str(year) for year in years], 4)
        rows.append([KeyboardButton(text=ALL_YEARS_LABEL)])
    elif category == "gender":
        rows = [
            [
                KeyboardButton(text=GENDER_FILTER_LABELS["M"]),
                KeyboardButton(text=GENDER_FILTER_LABELS["F"]),
            ],
            [KeyboardButton(text=ALL_GENDERS_LABEL)],
        ]
    elif category == "preference":
        rows = [
            [KeyboardButton(text=label) for label in PREFERENCE_LABELS.values()],
            [KeyboardButton(text=ALL_PREFERENCES_LABEL)],
        ]
    else:
        rows = []
    rows.append(
        [
            KeyboardButton(text=FILTER_DONE_LABEL),
            KeyboardButton(text=FILTER_BACK_LABEL),
        ]
    )
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih satu atau beberapa, lalu Selesai",
    )


def post_delete_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=POST_DELETE_CREATE_LABEL),
                KeyboardButton(text=POST_DELETE_LATER_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
        input_field_placeholder="Pilih tindakan setelah penghapusan",
    )
