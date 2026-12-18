from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import text

from app.core.config import Settings
from app.core.database import Database
from app.database.models import User
from app.integrations.email.base import EmailSender
from app.modules.administration.service import AdministrationService
from app.modules.authentication.service import AuthenticationService
from app.modules.discovery.service import DiscoveryService
from app.modules.likes.service import LikesService
from app.modules.matching.service import MatchingService
from app.modules.moderation.service import ModerationService
from app.modules.profiles.service import ProfileService

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres@127.0.0.1:55432/telmatch_test",
)
ALLOWED_DOMAIN = "student.telmatch.id"


class RecordingEmailSender(EmailSender):
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.failure: Exception | None = None

    async def send_otp(self, to_email: str, otp: str, expires_in_seconds: int) -> None:
        if self.failure is not None:
            raise self.failure
        self.sent.append(
            {"to_email": to_email, "otp": otp, "expires_in_seconds": expires_in_seconds}
        )


@pytest.fixture(scope="session")
def migrated_database() -> None:
    async def reset_schema() -> None:
        db = Database(TEST_DATABASE_URL)
        async with db.engine.begin() as conn:
            await conn.execute(text("DROP SCHEMA public CASCADE"))
            await conn.execute(text("CREATE SCHEMA public"))
        await db.dispose()

    asyncio.run(reset_schema())
    env = {**os.environ, "DATABASE_URL": TEST_DATABASE_URL}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        app_name="TelMatch",
        bot_token="123456:TEST-TOKEN",
        database_url=TEST_DATABASE_URL,
        secret_key="test-secret-key-0123456789abcdef",
        allowed_email_domains=[ALLOWED_DOMAIN],
        email_backend="console",
        admin_telegram_ids=[999999],
        faculties=["Fakultas A", "Fakultas B"],
        academic_years=[2022, 2023, 2024],
        like_max_per_minute=30,
        report_max_per_hour=10,
    )


@pytest_asyncio.fixture
async def database(migrated_database: None) -> AsyncIterator[Database]:
    db = Database(TEST_DATABASE_URL)
    async with db.engine.begin() as conn:
        await conn.execute(text("TRUNCATE users RESTART IDENTITY CASCADE"))
    yield db
    await db.dispose()


@pytest.fixture(scope="session")
def email_sender() -> RecordingEmailSender:
    return RecordingEmailSender()


@pytest.fixture(autouse=True)
def _reset_email_sender(email_sender: RecordingEmailSender) -> None:
    email_sender.sent.clear()
    email_sender.failure = None


@pytest.fixture
def auth_service(
    database: Database, settings: Settings, email_sender: RecordingEmailSender
) -> AuthenticationService:
    return AuthenticationService(database.session_factory, settings, email_sender)


@pytest.fixture
def profile_service(database: Database, settings: Settings) -> ProfileService:
    return ProfileService(database.session_factory, settings)


@pytest.fixture
def discovery_service(database: Database) -> DiscoveryService:
    return DiscoveryService(database.session_factory)


@pytest.fixture
def likes_service(database: Database, settings: Settings) -> LikesService:
    return LikesService(database.session_factory, settings)


@pytest.fixture
def matching_service(database: Database) -> MatchingService:
    return MatchingService(database.session_factory)


@pytest.fixture
def moderation_service(database: Database, settings: Settings) -> ModerationService:
    return ModerationService(database.session_factory, settings)


@pytest.fixture
def admin_service(database: Database, settings: Settings) -> AdministrationService:
    return AdministrationService(database.session_factory, settings)


ProfileFactory = Callable[..., Awaitable[User]]


@pytest_asyncio.fixture
async def make_user(
    auth_service: AuthenticationService,
    profile_service: ProfileService,
    email_sender: RecordingEmailSender,
) -> ProfileFactory:
    async def _make(
        telegram_id: int,
        *,
        name: str = "User",
        gender: str = "M",
        preference: str = "dating",
        academic_year: int = 2023,
        faculty: str = "Fakultas A",
        description: str = "Halo semua",
        photo_file_id: str = "photo-file-id",
        verify: bool = True,
        create_profile: bool = True,
        discovery_enabled: bool = True,
    ) -> User:
        await auth_service.get_or_create_user(telegram_id)
        if verify:
            await auth_service.request_email_verification(
                telegram_id, f"user{telegram_id}@{ALLOWED_DOMAIN}"
            )
            otp = email_sender.sent[-1]["otp"]
            user = await auth_service.verify_email(telegram_id, otp)
        else:
            user = await auth_service.get_user_by_telegram_id(telegram_id)
            assert user is not None
        if create_profile:
            await profile_service.create_profile(
                user.id,
                {
                    "photo_file_id": photo_file_id,
                    "gender": gender,
                    "name": name,
                    "academic_year": academic_year,
                    "faculty": faculty,
                    "description": description,
                    "preference": preference,
                },
            )
        if not discovery_enabled:
            await profile_service.set_discovery_enabled(user.id, False)
        return user

    return _make
