"""Insert local demo users for manual discovery testing.

Development/testing only. Creates Campus Outfit-approved accounts with placeholder photo
file IDs that Telegram will reject; the bot falls back to text presentation.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.config import load_database_url
from app.core.database import Database
from app.database.models import CampusOutfitVerification, Profile, User

DEMO_PROFILES = [
    {
        "telegram_id": 900000001,
        "name": "Demo Satu",
        "gender": "M",
        "academic_year": 2023,
        "faculty": "Fakultas Informatika",
        "description": "Akun demo untuk pengujian discovery (preferensi dating).",
        "preference": "dating",
    },
    {
        "telegram_id": 900000002,
        "name": "Demo Dua",
        "gender": "F",
        "academic_year": 2022,
        "faculty": "Fakultas Teknik Elektro",
        "description": "Akun demo untuk pengujian discovery (preferensi dating).",
        "preference": "dating",
    },
    {
        "telegram_id": 900000003,
        "name": "Demo Tiga",
        "gender": "F",
        "academic_year": 2024,
        "faculty": "Fakultas Ekonomi dan Bisnis",
        "description": "Akun demo untuk pengujian discovery (preferensi just friend).",
        "preference": "just_friend",
    },
    {
        "telegram_id": 900000004,
        "name": "Demo Empat",
        "gender": "M",
        "academic_year": 2023,
        "faculty": "Fakultas Informatika",
        "description": "Akun demo untuk pengujian discovery (preferensi study buddy).",
        "preference": "study_buddy",
    },
]


async def seed() -> int:
    database = Database(load_database_url())
    inserted = 0
    now = datetime.now(UTC)
    try:
        async with database.session_factory() as session:
            async with session.begin():
                for item in DEMO_PROFILES:
                    await session.execute(
                        pg_insert(User)
                        .values(
                            telegram_id=item["telegram_id"],
                            account_status="active",
                            discovery_enabled=True,
                        )
                        .on_conflict_do_nothing(index_elements=["telegram_id"])
                    )
                    user = (
                        await session.execute(
                            select(User).where(User.telegram_id == item["telegram_id"])
                        )
                    ).scalar_one()
                    approved = (
                        await session.execute(
                            select(CampusOutfitVerification).where(
                                CampusOutfitVerification.user_id == user.id,
                                CampusOutfitVerification.status == "APPROVED",
                            )
                        )
                    ).scalar_one_or_none()
                    if approved is None:
                        session.add(
                            CampusOutfitVerification(
                                user_id=user.id,
                                status="APPROVED",
                                consent_at=now,
                                submitted_at=now,
                                decided_at=now,
                                reviewed_by_admin_telegram_id=0,
                            )
                        )
                    existing = (
                        await session.execute(select(Profile).where(Profile.user_id == user.id))
                    ).scalar_one_or_none()
                    if existing is not None:
                        continue
                    session.add(
                        Profile(
                            user_id=user.id,
                            photo_file_id=f"demo-photo-{item['telegram_id']}",
                            gender=item["gender"],
                            name=item["name"],
                            academic_year=item["academic_year"],
                            faculty=item["faculty"],
                            description=item["description"],
                            preference=item["preference"],
                        )
                    )
                    inserted += 1
    finally:
        await database.dispose()
    return inserted


def main() -> None:
    inserted = asyncio.run(seed())
    print(f"Seed complete. New profiles inserted: {inserted}")  # noqa: T201


if __name__ == "__main__":
    main()
