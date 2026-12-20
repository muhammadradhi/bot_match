from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

import pytest
import pytest_asyncio
from argon2 import PasswordHasher
from sqlalchemy import text

from app.core.config import Settings
from app.core.database import Database
from app.database.models import User
from app.integrations.storage.file import PrivateFileStorage
from app.modules.administration.service import AdministrationService
from app.modules.authentication.service import AuthenticationService
from app.modules.discovery.service import DiscoveryService
from app.modules.likes.service import LikesService
from app.modules.matching.service import MatchingService
from app.modules.moderation.service import ModerationService
from app.modules.profiles.service import ProfileService
from app.modules.verification.repository import VerificationRepository
from app.modules.verification.service import VerificationService

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres@127.0.0.1:55432/telmatch_test",
)
ADMIN_TELEGRAM_ID = 999999
ADMIN_BOT_PASSWORD = "admin-test-password-123"
ADMIN_BOT_PASSWORD_HASH = PasswordHasher(
    time_cost=1, memory_cost=8, parallelism=1
).hash(ADMIN_BOT_PASSWORD)
VALID_PHOTO_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 64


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
        admin_telegram_ids=[ADMIN_TELEGRAM_ID],
        admin_bot_password_hash=ADMIN_BOT_PASSWORD_HASH,
        faculties=["Fakultas A", "Fakultas B"],
        academic_years=[2022, 2023, 2024],
        like_max_per_minute=30,
        report_max_per_hour=10,
    )


@pytest_asyncio.fixture
async def database(migrated_database: None) -> AsyncIterator[Database]:
    db = Database(TEST_DATABASE_URL)
    async with db.engine.begin() as conn:
        await conn.execute(
            text("TRUNCATE users, admin_audit_logs RESTART IDENTITY CASCADE")
        )
    yield db
    await db.dispose()


@pytest.fixture
def storage(tmp_path: Path) -> PrivateFileStorage:
    return PrivateFileStorage(tmp_path / "private_campus_outfit")


@pytest.fixture
def auth_service(database: Database, storage: PrivateFileStorage) -> AuthenticationService:
    return AuthenticationService(database.session_factory, storage)


@pytest.fixture
def verification_service(
    database: Database, settings: Settings, storage: PrivateFileStorage
) -> VerificationService:
    return VerificationService(database.session_factory, settings, storage)


@pytest.fixture
def profile_service(database: Database, settings: Settings) -> ProfileService:
    return ProfileService(database.session_factory, settings)


@pytest.fixture
def discovery_service(database: Database, settings: Settings) -> DiscoveryService:
    return DiscoveryService(database.session_factory, settings)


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
def admin_service(
    database: Database, settings: Settings, verification_service: VerificationService
) -> AdministrationService:
    return AdministrationService(
        database.session_factory, settings, verification_service
    )


ProfileFactory = Callable[..., Awaitable[User]]
_UNSET = object()


@pytest_asyncio.fixture
async def make_user(
    auth_service: AuthenticationService,
    profile_service: ProfileService,
    verification_service: VerificationService,
    database: Database,
) -> ProfileFactory:
    async def _make(
        telegram_id: int,
        *,
        name: str = "User",
        gender: str = "M",
        preference: str = "dating",
        academic_year: int = 2023,
        faculty: str = "Fakultas A",
        description: str | None = "Halo semua",
        photo_file_id: str = "photo-file-id",
        verify: bool = True,
        pending_verification: bool = False,
        create_profile: bool = True,
        discovery_enabled: bool = True,
        username: str | None | object = _UNSET,
    ) -> User:
        await auth_service.get_or_create_user(telegram_id)
        if username is _UNSET:
            username = f"user{telegram_id}"
        if username is not None:
            await auth_service.update_telegram_username(telegram_id, username)
        user = await auth_service.get_user_by_telegram_id(telegram_id)
        assert user is not None
        if pending_verification:
            await verification_service.submit_campus_outfit(
                user.id, VALID_PHOTO_BYTES, consent=True
            )
        elif verify:
            await verification_service.submit_campus_outfit(
                user.id, VALID_PHOTO_BYTES, consent=True
            )
            async with database.session_factory() as session:
                pending = await VerificationRepository(session).get_pending_for_user(user.id)
            assert pending is not None
            await verification_service.decide(pending.id, ADMIN_TELEGRAM_ID, approve=True)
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
        refreshed = await auth_service.get_user_by_telegram_id(telegram_id)
        assert refreshed is not None
        return refreshed

    return _make
