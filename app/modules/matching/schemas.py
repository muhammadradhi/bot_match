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


@dataclass(frozen=True)
class MatchNotification:
    match_id: int
    user_one_telegram_id: int
    user_one_profile: ProfileInfo
    user_two_telegram_id: int
    user_two_profile: ProfileInfo
