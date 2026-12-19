"""Safe text formatting for Telegram messages."""

from __future__ import annotations

from html import escape
from typing import Any

from app.core.constants import (
    ACCOUNT_STATUS_LABELS,
    GENDER_LABELS,
    PREFERENCE_LABELS,
    REPORT_CATEGORY_LABELS,
    REPORT_STATUS_LABELS,
)
from app.modules.profiles.schemas import ProfileInfo


def _safe(value: object) -> str:
    return escape(str(value), quote=False)


def gender_label(gender: str) -> str:
    return GENDER_LABELS.get(gender, gender)


def preference_label(preference: str) -> str:
    return PREFERENCE_LABELS.get(preference, preference)


def report_category_label(category: str) -> str:
    return REPORT_CATEGORY_LABELS.get(category, category)


def report_status_label(status: str) -> str:
    return REPORT_STATUS_LABELS.get(status, status)


def account_status_label(status: str) -> str:
    return ACCOUNT_STATUS_LABELS.get(status, status)


def profile_caption(profile: ProfileInfo | Any, *, heading: str | None = None) -> str:
    lines: list[str] = []
    if heading:
        lines.append(heading)
        lines.append("")
    lines.extend(
        [
            f"<b>{_safe(profile.name)}</b>",
            f"Gender: {gender_label(profile.gender)}",
            f"Angkatan: {profile.academic_year}",
            f"Fakultas: {_safe(profile.faculty)}",
            f"Preferensi: {preference_label(profile.preference)}",
        ]
    )
    description = profile.description
    if isinstance(description, str) and description.strip():
        lines.extend(["", _safe(description)])
    return "\n".join(lines)


def match_caption(
    other_profile: ProfileInfo, *, heading: str, contact_note: str | None = None
) -> str:
    body = profile_caption(other_profile, heading=heading)
    note = contact_note or "Username Telegram ditampilkan otomatis selama match aktif."
    return f"{body}\n\n{note}"


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"
