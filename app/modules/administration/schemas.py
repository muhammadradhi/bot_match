"""Administration view models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AdminStats:
    total_users: int
    verified_users: int
    profiles: int
    active_matches: int
    open_reports: int
