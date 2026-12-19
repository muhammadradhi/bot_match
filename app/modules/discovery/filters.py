"""Discovery partner filter values and effective-filter derivation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.constants import Gender, Preference
from app.core.exceptions import ValidationError


@dataclass(frozen=True)
class EffectiveFilters:
    faculties: tuple[str, ...]
    academic_years: tuple[int, ...]
    genders: tuple[str, ...]
    preferences: tuple[str, ...]


@dataclass(frozen=True)
class DiscoveryFilterView:
    faculties: tuple[str, ...]
    academic_years: tuple[int, ...]
    genders: tuple[str, ...]
    preferences: tuple[str, ...]

    @property
    def all_faculties(self) -> bool:
        return not self.faculties

    @property
    def all_academic_years(self) -> bool:
        return not self.academic_years

    @property
    def all_genders(self) -> bool:
        return not self.genders

    @property
    def all_preferences(self) -> bool:
        return not self.preferences


def effective_filters(row: Any, viewer_preference: str) -> EffectiveFilters:
    """Resolve stored filters; missing row keeps the default same-preference rule.

    Empty lists on a stored row mean "Semua" (unrestricted for that dimension).
    """
    if row is None:
        return EffectiveFilters(
            faculties=(),
            academic_years=(),
            genders=(),
            preferences=(viewer_preference,),
        )
    return EffectiveFilters(
        faculties=tuple(row.faculties or ()),
        academic_years=tuple(int(year) for year in (row.academic_years or ())),
        genders=tuple(row.genders or ()),
        preferences=tuple(row.preferences or ()),
    )


def view_from_row(row: Any | None, viewer_preference: str | None) -> DiscoveryFilterView:
    if row is None:
        return DiscoveryFilterView(
            faculties=(),
            academic_years=(),
            genders=(),
            preferences=(viewer_preference,) if viewer_preference else (),
        )
    return DiscoveryFilterView(
        faculties=tuple(row.faculties or ()),
        academic_years=tuple(int(year) for year in (row.academic_years or ())),
        genders=tuple(row.genders or ()),
        preferences=tuple(row.preferences or ()),
    )


def _dedupe(values: list[Any]) -> list[Any]:
    seen: set[Any] = set()
    result: list[Any] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def validate_faculties(values: list[str], allowed: list[str]) -> list[str]:
    cleaned = [str(value).strip() for value in values]
    for faculty in cleaned:
        if faculty not in allowed:
            raise ValidationError("Fakultas filter tidak valid.")
    return _dedupe(cleaned)


def validate_academic_years(values: list[int], allowed: list[int]) -> list[int]:
    result: list[int] = []
    for value in values:
        try:
            year = int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Angkatan filter tidak valid.") from exc
        if year not in allowed:
            raise ValidationError("Angkatan filter tidak valid.")
        result.append(year)
    return _dedupe(result)


def validate_genders(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        normalized = str(value).strip()
        lowered = normalized.lower()
        if lowered in {"m", "male", "laki-laki", "laki laki"}:
            gender = Gender.M.value
        elif lowered in {"f", "female", "perempuan"}:
            gender = Gender.F.value
        else:
            raise ValidationError("Gender filter tidak valid.")
        result.append(gender)
    return _dedupe(result)


def validate_preferences(values: list[str]) -> list[str]:
    allowed = {item.value for item in Preference}
    result: list[str] = []
    for value in values:
        normalized = str(value).strip().lower()
        if normalized not in allowed:
            raise ValidationError("Preferensi filter tidak valid.")
        result.append(normalized)
    return _dedupe(result)
