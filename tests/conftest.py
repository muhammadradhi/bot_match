from __future__ import annotations

import asyncio
import itertools
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from aiogram.methods import (
    AnswerCallbackQuery,
    DeleteMessage,
    EditMessageText,
    GetFile,
    SendMessage,
    SendPhoto,
)
from aiogram.methods.base import TelegramMethod
from aiogram.types import (
    CallbackQuery,
    Chat,
    File,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    PhotoSize,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    Update,
)
from aiogram.types import User as TgUser
from argon2 import PasswordHasher
from sqlalchemy import text
from sqlalchemy.pool import NullPool

from app.admin_bot.dispatcher import create_admin_dispatcher
from app.bot import create_bot
from app.bot.container import build_services
from app.bot.dispatcher import create_dispatcher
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
ADMIN_BOT_PASSWORD_HASH = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(
    ADMIN_BOT_PASSWORD
)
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


@pytest.fixture(scope="session")
def admin_dispatcher(migrated_database: None, settings: Settings, tmp_path_factory) -> Dispatcher:
    db = Database(TEST_DATABASE_URL, poolclass=NullPool)
    storage = PrivateFileStorage(tmp_path_factory.mktemp("admin_bot_bootstrap"))
    services = build_services(settings, database=db, storage=storage)
    notifier_bot = create_bot("123456:PUBLIC-TEST")
    return create_admin_dispatcher(services, notifier_bot)


@pytest_asyncio.fixture
async def database(migrated_database: None) -> AsyncIterator[Database]:
    db = Database(TEST_DATABASE_URL)
    async with db.engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE users, admin_audit_logs, shutdown_announcements, "
                "broadcast_delivery_status, general_announcements, "
                "general_announcement_deliveries RESTART IDENTITY CASCADE"
            )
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
    return AdministrationService(database.session_factory, settings, verification_service)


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


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod[Any]] = []
        self._ids = itertools.count(1000)

    async def close(self) -> None:
        return None

    async def stream_content(  # noqa: ASYNC109
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> Any:
        yield VALID_PHOTO_BYTES

    def _next_id(self) -> int:
        return next(self._ids)

    async def make_request(  # noqa: ASYNC109
        self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None
    ) -> Any:
        self.requests.append(method)
        now = datetime.now(UTC)
        if isinstance(method, GetFile):
            return File(
                file_id=method.file_id,
                file_unique_id="unique-file",
                file_size=len(VALID_PHOTO_BYTES),
                file_path="photos/campus_outfit.jpg",
            )
        if isinstance(method, SendMessage):
            return Message(
                message_id=self._next_id(),
                date=now,
                chat=Chat(id=int(method.chat_id), type="private"),
                text=method.text,
            )
        if isinstance(method, SendPhoto):
            file_id = method.photo if isinstance(method.photo, str) else "input-file"
            return Message(
                message_id=self._next_id(),
                date=now,
                chat=Chat(id=int(method.chat_id), type="private"),
                caption=method.caption,
                photo=[PhotoSize(file_id=file_id, file_unique_id="uniq", width=800, height=800)],
            )
        if isinstance(method, AnswerCallbackQuery):
            return True
        if isinstance(method, DeleteMessage):
            return True
        if isinstance(method, EditMessageText):
            return Message(
                message_id=method.message_id if isinstance(method.message_id, int) else 1,
                date=now,
                chat=Chat(id=1, type="private"),
                text=method.text,
            )
        raise AssertionError(f"Unexpected Telegram method: {type(method).__name__}")

    @property
    def messages(self) -> list[SendMessage]:
        return [r for r in self.requests if isinstance(r, SendMessage)]

    @property
    def photos(self) -> list[SendPhoto]:
        return [r for r in self.requests if isinstance(r, SendPhoto)]

    @property
    def callback_answers(self) -> list[AnswerCallbackQuery]:
        return [r for r in self.requests if isinstance(r, AnswerCallbackQuery)]

    def clear(self) -> None:
        self.requests.clear()


class BotHarness:
    def __init__(self, bot: Bot, dispatcher: Dispatcher, session: FakeSession, services) -> None:
        self.bot = bot
        self.dispatcher = dispatcher
        self.session = session
        self.services = services
        self._update_ids = itertools.count(1)
        self.usernames: dict[int, str] = {}

    def clear(self) -> None:
        self.session.requests.clear()

    @property
    def messages(self) -> list[SendMessage]:
        return [r for r in self.session.requests if isinstance(r, SendMessage)]

    @property
    def photos(self) -> list[SendPhoto]:
        return [r for r in self.session.requests if isinstance(r, SendPhoto)]

    @property
    def callback_answers(self) -> list[AnswerCallbackQuery]:
        return [r for r in self.session.requests if isinstance(r, AnswerCallbackQuery)]

    async def _tg_user(self, chat_id: int, username: str | None = None) -> TgUser:
        if username is not None:
            resolved = username or None
        else:
            resolved = self.usernames.get(chat_id)
            if resolved is None:
                user = await self.services.auth_service.get_user_by_telegram_id(chat_id)
                resolved = user.telegram_username if user is not None else None
        return TgUser(id=chat_id, is_bot=False, first_name="Tester", username=resolved)

    async def send_message(
        self,
        chat_id: int,
        text: str,
        *,
        username: str | None = None,
        chat_type: str = "private",
        chat_id_override: int | None = None,
    ) -> None:
        update_id = next(self._update_ids)
        message = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(
                id=chat_id_override if chat_id_override is not None else chat_id,
                type=chat_type,
            ),
            from_user=await self._tg_user(chat_id, username),
            text=text,
        )
        await self.dispatcher.feed_update(self.bot, Update(update_id=update_id, message=message))

    async def send_photo(
        self,
        chat_id: int,
        file_id: str,
        *,
        file_size: int = 1024,
        username: str | None = None,
    ) -> None:
        update_id = next(self._update_ids)
        message = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="private"),
            from_user=await self._tg_user(chat_id, username),
            photo=[
                PhotoSize(file_id="small-id", file_unique_id="small", width=90, height=90),
                PhotoSize(
                    file_id=file_id,
                    file_unique_id="large",
                    width=800,
                    height=800,
                    file_size=file_size,
                ),
            ],
        )
        await self.dispatcher.feed_update(self.bot, Update(update_id=update_id, message=message))

    async def click(
        self,
        chat_id: int,
        data: str,
        *,
        username: str | None = None,
        chat_type: str = "private",
        chat_id_override: int | None = None,
    ) -> None:
        update_id = next(self._update_ids)
        user = await self._tg_user(chat_id, username)
        stub = Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(
                id=chat_id_override if chat_id_override is not None else chat_id,
                type=chat_type,
            ),
            from_user=user,
            text="stub",
        )
        callback = CallbackQuery(
            id=str(update_id),
            from_user=user,
            chat_instance="test-chat-instance",
            data=data,
            message=stub,
        )
        await self.dispatcher.feed_update(
            self.bot, Update(update_id=update_id, callback_query=callback)
        )


def _reply_labels(request: SendMessage | SendPhoto) -> list[str]:
    markup = getattr(request, "reply_markup", None)
    if isinstance(markup, ReplyKeyboardMarkup):
        return [button.text for row in markup.keyboard for button in row]
    return []


def _inline_buttons(request: SendMessage | SendPhoto) -> list[InlineKeyboardButton]:
    markup = getattr(request, "reply_markup", None)
    if isinstance(markup, InlineKeyboardMarkup):
        return [button for row in markup.inline_keyboard for button in row]
    return []


def _has_remove_keyboard(request: SendMessage | SendPhoto) -> bool:
    return isinstance(getattr(request, "reply_markup", None), ReplyKeyboardRemove)


def _all_sent_text(harness: BotHarness) -> str:
    parts: list[str] = []
    for request in harness.session.requests:
        if isinstance(request, SendMessage) and request.text:
            parts.append(request.text)
        if isinstance(request, SendPhoto) and request.caption:
            parts.append(request.caption)
        if isinstance(request, AnswerCallbackQuery) and request.text:
            parts.append(request.text)
    return "\n".join(parts)


def _assert_no_internal_error(harness: BotHarness) -> None:
    assert "Terjadi kesalahan" not in _all_sent_text(harness)


@pytest.fixture(scope="session")
def harness(migrated_database: None, settings: Settings, tmp_path_factory) -> BotHarness:
    db = Database(TEST_DATABASE_URL, poolclass=NullPool)
    storage = PrivateFileStorage(tmp_path_factory.mktemp("campus_outfit_harness"))
    services = build_services(settings, database=db, storage=storage)
    session = FakeSession()
    bot = Bot(
        token="123456:TEST-TOKEN",
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = create_dispatcher(services)
    return BotHarness(bot, dispatcher, session, services)


@pytest_asyncio.fixture(autouse=True)
async def reset_functional_state(request: pytest.FixtureRequest) -> Any:
    if "functional" not in request.node.path.parts:
        yield
        return
    db = Database(TEST_DATABASE_URL)
    async with db.engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE users, admin_audit_logs, shutdown_announcements, "
                "broadcast_delivery_status, general_announcements, "
                "general_announcement_deliveries RESTART IDENTITY CASCADE"
            )
        )
    await db.dispose()
    harness = request.getfixturevalue("harness")
    harness.clear()
    memory = getattr(harness.dispatcher.storage, "storage", None)
    if isinstance(memory, dict):
        memory.clear()
    root = harness.services.storage._root
    if root.exists():
        for path in root.iterdir():
            if path.is_file():
                path.unlink()
    yield
