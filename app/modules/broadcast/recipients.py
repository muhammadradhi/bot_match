"""Shared recipient discovery for broadcast-style announcements.

Both shutdown announcements and general announcements target every registered
user (``users.telegram_id``), regardless of registration, profile, consent, or
Campus Outfit verification state. The list is distinct and ordered so no
recipient receives duplicate sends.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User


async def all_recipient_telegram_ids(session: AsyncSession) -> list[int]:
    statement = select(User.telegram_id).distinct().order_by(User.telegram_id.asc())
    result = await session.execute(statement)
    return [int(row[0]) for row in result.all()]
