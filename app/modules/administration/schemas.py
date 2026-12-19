"""Administration view models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.modules.profiles.schemas import ProfileInfo


@dataclass(frozen=True)
class AdminStats:
    total_users: int
    verified_users: int
    profiles: int
    active_matches: int
    open_reports: int
    pending_verifications: int = 0
    active_users: int = 0
    approved_verifications: int = 0
    rejected_verifications: int = 0
    suspended_users: int = 0
    banned_users: int = 0


@dataclass(frozen=True)
class AdminUserSummary:
    user_id: int
    telegram_id: int
    name: str | None
    account_status: str
    verification_status: str | None
    has_profile: bool


@dataclass(frozen=True)
class UserModerationHistoryItem:
    report_id: int
    role: str
    category: str
    status: str
    created_at: datetime
    reviewed_at: datetime | None


@dataclass(frozen=True)
class AdminUserDetail:
    user_id: int
    telegram_id: int
    account_status: str
    discovery_enabled: bool
    created_at: datetime
    verification_status: str | None
    verification_submitted_at: datetime | None
    verification_decided_at: datetime | None
    verification_rejection_reason: str | None
    profile: ProfileInfo | None
    moderation_history: tuple[UserModerationHistoryItem, ...]


@dataclass(frozen=True)
class ReportReviewResult:
    report_id: int
    action: str
    report_status: str
    reported_user_id: int | None
    target_telegram_id: int | None
    account_status: str | None


@dataclass(frozen=True)
class UserModerationResult:
    user_id: int
    telegram_id: int
    previous_status: str
    account_status: str


@dataclass(frozen=True)
class AdminAuditView:
    id: int
    admin_telegram_id: int
    action: str
    target_type: str
    target_id: int | None
    details: dict[str, Any]
    created_at: datetime
