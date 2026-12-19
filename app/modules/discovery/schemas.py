"""Discovery view models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CandidateView:
    user_id: int
    photo_file_id: str
    gender: str
    name: str
    academic_year: int
    faculty: str
    description: str | None
    preference: str
