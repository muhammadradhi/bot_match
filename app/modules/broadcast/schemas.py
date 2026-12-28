"""Shutdown announcement and broadcast view models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ShutdownAnnouncementView:
    announcement_id: int
    announcement_type: str
    title: str
    content: str
    status: str
    total_targets: int
    successful: int
    failed: int
    started_at: datetime | None
    completed_at: datetime | None
    recovery_status: str
    recovery_total: int
    recovery_successful: int
    recovery_failed: int
    recovery_started_at: datetime | None
    recovery_completed_at: datetime | None
    admin_telegram_id: int
    created_at: datetime


@dataclass(frozen=True)
class BroadcastDeliveryResult:
    announcement_id: int
    telegram_id: int
    delivery_type: str
    status: str
    error_reason: str | None
    sent_at: datetime | None


@dataclass(frozen=True)
class BroadcastReport:
    announcement_id: int
    announcement_type: str
    total_targets: int
    successful: int
    failed: int
    recovery_status: str
    recovery_total: int
    recovery_successful: int
    recovery_failed: int
    failures: list[BroadcastDeliveryResult]

    @property
    def is_complete(self) -> bool:
        return self.successful + self.failed == self.total_targets


@dataclass(frozen=True)
class PendingRecovery:
    announcement_id: int
    announcement_type: str
    admin_telegram_id: int
    created_at: datetime
