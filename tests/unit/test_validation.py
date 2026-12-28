from __future__ import annotations

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.core.exceptions import ValidationError
from app.modules.authentication.service import normalize_telegram_username
from app.modules.discovery.filters import (
    effective_filters,
    validate_academic_years,
    validate_faculties,
    validate_genders,
    validate_preferences,
    view_from_row,
)
from app.modules.moderation.schemas import ReportInput
from app.modules.profiles.service import ProfileService


def _valid_payload() -> dict[str, object]:
    return {
        "photo_file_id": "AgACAgUAAxkBAAI",
        "gender": "M",
        "name": "Budi",
        "academic_year": 2023,
        "faculty": "Fakultas A",
        "description": "Halo, saya Budi.",
        "preference": "dating",
    }


def test_report_description_optional_and_bounded() -> None:
    assert ReportInput(category="spam", description="   ").description is None
    with pytest.raises(PydanticValidationError):
        ReportInput(category="spam", description="x" * 501)
    with pytest.raises(PydanticValidationError):
        ReportInput(category="unknown")


def test_profile_validation_accepts_valid_payload(settings) -> None:
    service = ProfileService(None, settings)  # type: ignore[arg-type]
    result = service.validate_payload(_valid_payload())
    assert result.name == "Budi"


def test_profile_description_is_optional(settings) -> None:
    service = ProfileService(None, settings)  # type: ignore[arg-type]
    for value in (None, "", "   "):
        payload = _valid_payload()
        payload["description"] = value
        result = service.validate_payload(payload)
        assert result.description is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", " "),
        ("name", "A"),
        ("name", "x" * 51),
        ("description", "x" * 501),
        ("gender", "X"),
        ("preference", "friends"),
        ("academic_year", 1999),
        ("faculty", "Fakultas Tidak Ada"),
        ("photo_file_id", ""),
    ],
)
def test_profile_validation_rejects_invalid_fields(settings, field: str, value: object) -> None:
    service = ProfileService(None, settings)  # type: ignore[arg-type]
    payload = _valid_payload()
    payload[field] = value
    with pytest.raises(ValidationError):
        service.validate_payload(payload)


def test_profile_input_is_trimmed(settings) -> None:
    service = ProfileService(None, settings)  # type: ignore[arg-type]
    payload = _valid_payload()
    payload["name"] = "  Budi   Santoso  "
    payload["description"] = "  halo  "
    result = service.validate_payload(payload)
    assert result.name == "Budi Santoso"
    assert result.description == "halo"


def test_faculty_choices_and_display_use_updated_name() -> None:
    from app.bot.keyboards.reply import (
        edit_step_keyboard,
        filter_keyboard,
        wizard_step_keyboard,
    )
    from app.bot.utils.formatting import profile_caption
    from app.core.constants import DEFAULT_FACULTIES
    from app.modules.profiles.schemas import ProfileInfo

    new_name = "Fakultas Komunikasi dan Ilmu Sosial"
    old_name = "Fakultas Komunikasi dan Bisnis"
    keyboards = [
        wizard_step_keyboard("faculty", faculties=DEFAULT_FACULTIES, years=[2024]),
        edit_step_keyboard("faculty", faculties=DEFAULT_FACULTIES, years=[2024]),
        filter_keyboard("faculty", faculties=DEFAULT_FACULTIES, years=[2024]),
    ]
    for keyboard in keyboards:
        labels = [button.text for row in keyboard.keyboard for button in row]
        assert new_name in labels
        assert old_name not in labels

    legacy = ProfileInfo(
        photo_file_id="photo",
        gender="F",
        name="Legacy",
        academic_year=2023,
        faculty=old_name,
        description=None,
        preference="dating",
    )
    assert old_name in profile_caption(legacy)

    current = ProfileInfo(
        photo_file_id="photo",
        gender="F",
        name="Current",
        academic_year=2023,
        faculty=new_name,
        description=None,
        preference="dating",
    )
    assert new_name in profile_caption(current)


def test_telegram_username_normalization() -> None:
    assert normalize_telegram_username("  @Student_01 ") == "student_01"
    assert normalize_telegram_username("valid_name") == "valid_name"
    assert normalize_telegram_username("abc") is None
    assert normalize_telegram_username("bad name") is None
    assert normalize_telegram_username("x" * 33) is None
    assert normalize_telegram_username(None) is None


def test_discovery_filter_validation() -> None:
    faculties = ["Fakultas A", "Fakultas B"]
    years = [2022, 2023, 2024]
    assert validate_faculties(["Fakultas A", "Fakultas A", "Fakultas B"], faculties) == [
        "Fakultas A",
        "Fakultas B",
    ]
    assert validate_academic_years([2023, 2023, 2022], years) == [2023, 2022]
    assert validate_genders(["M", "Laki-laki", "f", "Perempuan", "F"]) == ["M", "F"]
    assert validate_preferences(["dating", "dating", "just_friend", "study_buddy"]) == [
        "dating",
        "just_friend",
        "study_buddy",
    ]

    with pytest.raises(ValidationError):
        validate_faculties(["Fakultas Z"], faculties)
    with pytest.raises(ValidationError):
        validate_academic_years([1999], years)
    with pytest.raises(ValidationError):
        validate_genders(["X"])
    with pytest.raises(ValidationError):
        validate_preferences(["friends"])


def test_effective_filters_default_and_empty_semantics() -> None:
    default = effective_filters(None, "dating")
    assert default.faculties == ()
    assert default.academic_years == ()
    assert default.genders == ()
    assert default.preferences == ("dating",)

    class Row:
        faculties: list[str] = []
        academic_years: list[int] = []
        genders: list[str] = []
        preferences: list[str] = []

    explicit_all = effective_filters(Row(), "dating")
    assert explicit_all.preferences == ()
    view = view_from_row(Row(), "dating")
    assert view.all_faculties and view.all_academic_years
    assert view.all_genders and view.all_preferences
