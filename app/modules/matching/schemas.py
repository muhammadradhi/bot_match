"""Matching view models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.modules.profiles.schemas import ProfileInfo


@dataclass(frozen=True)
class MatchView:
    match_id: int
    status: str
    matched_at: datetime
    other_user_id: int
    other_profile: ProfileInfo
    other_username: str | None = None
    chat_url: str | None = None
    incoming_note: str | None = None

    @property
    def is_active(self) -> bool:
        return self.status == "active"

    @property
    def contact_available(self) -> bool:
        return self.is_active and self.chat_url is not None


@dataclass(frozen=True)
class MatchNotification:
    match_id: int
    user_one_telegram_id: int
    user_one_profile: ProfileInfo
    user_one_username: str | None
    user_two_telegram_id: int
    user_two_profile: ProfileInfo
    user_two_username: str | None
    note_for_user_one: str | None = None
    note_for_user_two: str | None = None
