"""Keyboards for the profile creation wizard and profile editing."""

from __future__ import annotations

from collections.abc import Sequence

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.core.constants import GENDER_LABELS, PREFERENCE_LABELS


def _chunk_buttons(
    buttons: Sequence[InlineKeyboardButton], per_row: int
) -> list[list[InlineKeyboardButton]]:
    return [list(buttons[index : index + per_row]) for index in range(0, len(buttons), per_row)]


def gender_keyboard(prefix: str, *, back_callback: str | None = None) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text=GENDER_LABELS["M"], callback_data=f"{prefix}:gender:M"),
            InlineKeyboardButton(text=GENDER_LABELS["F"], callback_data=f"{prefix}:gender:F"),
        ]
    ]
    if back_callback:
        rows.append([InlineKeyboardButton(text="Kembali", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def year_keyboard(
    prefix: str, years: Sequence[int], *, back_callback: str | None = None
) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=str(year), callback_data=f"{prefix}:year:{year}")
        for year in years
    ]
    rows = _chunk_buttons(buttons, 4)
    if back_callback:
        rows.append([InlineKeyboardButton(text="Kembali", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def faculty_keyboard(
    prefix: str, faculties: Sequence[str], *, back_callback: str | None = None
) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=faculty, callback_data=f"{prefix}:faculty:{index}")
        for index, faculty in enumerate(faculties)
    ]
    rows = _chunk_buttons(buttons, 1)
    if back_callback:
        rows.append([InlineKeyboardButton(text="Kembali", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def preference_keyboard(prefix: str, *, back_callback: str | None = None) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=label, callback_data=f"{prefix}:pref:{key}")
        for key, label in PREFERENCE_LABELS.items()
    ]
    rows = _chunk_buttons(buttons, 3)
    if back_callback:
        rows.append([InlineKeyboardButton(text="Kembali", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def wizard_preview_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Ubah Data", callback_data="wz:pick"),
                InlineKeyboardButton(text="Simpan Profil", callback_data="wz:confirm"),
            ],
            [InlineKeyboardButton(text="Batal", callback_data="wz:cancel")],
        ]
    )


def wizard_pick_keyboard() -> InlineKeyboardMarkup:
    fields = [
        ("Foto", "photo"),
        ("Gender", "gender"),
        ("Nama", "name"),
        ("Angkatan", "year"),
        ("Fakultas", "faculty"),
        ("Deskripsi", "description"),
        ("Preferensi", "preference"),
    ]
    buttons = [
        InlineKeyboardButton(text=label, callback_data=f"wz:goto:{field}")
        for label, field in fields
    ]
    rows = _chunk_buttons(buttons, 3)
    rows.append([InlineKeyboardButton(text="Kembali ke Preview", callback_data="wz:show_preview")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def wizard_cancel_keyboard(*, back_callback: str | None = None) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if back_callback:
        rows.append([InlineKeyboardButton(text="Kembali", callback_data=back_callback)])
    rows.append([InlineKeyboardButton(text="Batal", callback_data="wz:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def edit_menu_keyboard() -> InlineKeyboardMarkup:
    fields = [
        ("Foto", "edit:photo"),
        ("Gender", "edit:gender"),
        ("Nama", "edit:name"),
        ("Angkatan", "edit:year"),
        ("Fakultas", "edit:faculty"),
        ("Deskripsi", "edit:description"),
        ("Preferensi", "edit:preference"),
    ]
    rows = _chunk_buttons(
        [InlineKeyboardButton(text=label, callback_data=data) for label, data in fields], 2
    )
    rows.append([InlineKeyboardButton(text="Kembali ke Profil", callback_data="menu:profile")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def edit_value_keyboard(
    field: str, settings_faculties: Sequence[str], years: Sequence[int]
) -> InlineKeyboardMarkup:
    if field == "gender":
        rows = [
            [
                InlineKeyboardButton(text=GENDER_LABELS["M"], callback_data="editval:gender:M"),
                InlineKeyboardButton(text=GENDER_LABELS["F"], callback_data="editval:gender:F"),
            ]
        ]
    elif field == "year":
        rows = _chunk_buttons(
            [
                InlineKeyboardButton(text=str(year), callback_data=f"editval:year:{year}")
                for year in years
            ],
            4,
        )
    elif field == "faculty":
        rows = _chunk_buttons(
            [
                InlineKeyboardButton(text=faculty, callback_data=f"editval:faculty:{index}")
                for index, faculty in enumerate(settings_faculties)
            ],
            1,
        )
    elif field == "preference":
        rows = _chunk_buttons(
            [
                InlineKeyboardButton(text=label, callback_data=f"editval:pref:{key}")
                for key, label in PREFERENCE_LABELS.items()
            ],
            3,
        )
    else:
        rows = []
    rows.append([InlineKeyboardButton(text="Batal", callback_data="profile:edit")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def edit_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Batal", callback_data="edit:cancel")]]
    )
