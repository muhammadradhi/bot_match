"""View models for general announcements."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class GeneralAnnouncementView:
    announcement_id: int
    content: str
    status: str
    total_targets: int
    successful: int
    failed: int
    admin_telegram_id: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


@dataclass(frozen=True)
class GeneralAnnouncementFailure:
    telegram_id: int
    error_reason: str | None


@dataclass(frozen=True)
class GeneralAnnouncementReport:
    announcement_id: int
    content: str
    status: str
    total_targets: int
    successful: int
    failed: int
    admin_telegram_id: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    failures: list[GeneralAnnouncementFailure]

    @property
    def is_complete(self) -> bool:
        return self.status == "completed"
