from __future__ import annotations

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.core.exceptions import ValidationError
from app.modules.authentication.schemas import EmailSubmission, OtpSubmission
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


def test_email_submission_normalizes_case() -> None:
    submission = EmailSubmission(email="  User.Name@Student.Telmatch.ID ")
    assert str(submission.email) == "user.name@student.telmatch.id"


def test_otp_submission_requires_six_digits() -> None:
    assert OtpSubmission(otp=" 123456 ").otp == "123456"
    for bad in ("12345", "abcdef", "1234567", ""):
        with pytest.raises(PydanticValidationError):
            OtpSubmission(otp=bad)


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


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", " "),
        ("name", "A"),
        ("name", "x" * 51),
        ("description", "   "),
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
