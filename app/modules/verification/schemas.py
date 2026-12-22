"""Verification view models and input validation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.core.constants import CAMPUS_OUTFIT_REJECTION_REASON_MAX_LENGTH


@dataclass(frozen=True)
class VerificationStatusView:
    status: str | None
    submitted_at: datetime | None
    decided_at: datetime | None
    rejection_reason: str | None
    verification_id: int | None = None


@dataclass(frozen=True)
class CampusOutfitDecisionResult:
    verification_id: int
    user_id: int
    telegram_id: int
    status: str
    rejection_reason: str | None
    evidence_deleted: bool


@dataclass(frozen=True)
class PendingCampusOutfitReview:
    verification_id: int
    user_id: int
    telegram_id: int
    submitted_at: datetime
    storage_key: str


@dataclass(frozen=True)
class CampusOutfitReviewDetail:
    verification_id: int
    user_id: int
    telegram_id: int
    status: str
    submitted_at: datetime
    decided_at: datetime | None
    rejection_reason: str | None
    reviewed_by_admin_telegram_id: int | None
    has_evidence: bool


def normalize_rejection_reason(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > CAMPUS_OUTFIT_REJECTION_REASON_MAX_LENGTH:
        raise ValueError(
            "Alasan penolakan maksimal "
            f"{CAMPUS_OUTFIT_REJECTION_REASON_MAX_LENGTH} karakter."
        )
    return cleaned
