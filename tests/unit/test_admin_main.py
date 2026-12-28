from __future__ import annotations

from types import SimpleNamespace

import pytest

import app.admin_bot.main as admin_main


class FakeSecret:
    def __init__(self, value: str) -> None:
        self._value = value

    def get_secret_value(self) -> str:
        return self._value


class FakeSession:
    def __init__(self, events: list[str], name: str) -> None:
        self.events = events
        self.name = name

    async def close(self) -> None:
        self.events.append(f"{self.name}_close")


class FakeBot:
    def __init__(self, events: list[str], name: str) -> None:
        self.name = name
        self.session = FakeSession(events, name)


class FakeBroadcastService:
    def __init__(self, events: list[str], *, fail: bool = False) -> None:
        self.events = events
        self.fail = fail
        self.bots: list[object] = []

    async def recover_pending_startups(self, bot) -> list[object]:
        self.events.append("recover")
        self.bots.append(bot)
        if self.fail:
            raise RuntimeError("recovery failed")
        return []


class FakeDatabase:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    async def dispose(self) -> None:
        self.events.append("db_dispose")


class FakeVerificationService:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    async def expire_stale_pending(self) -> int:
        self.events.append("expire")
        return 0

    async def cleanup_evidence(self) -> int:
        self.events.append("cleanup")
        return 0


class FakeDispatcher:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def resolve_used_update_types(self) -> list[str]:
        return []

    async def start_polling(self, bot, allowed_updates=None) -> None:
        self.events.append("polling")


def _settings(
    *,
    admin_bot_token: str | None,
    admin_ids: list[int] | None = None,
    password_hash: str | None = "argon2-hash",
):
    return SimpleNamespace(
        app_env="test",
        log_level="INFO",
        bot_token=FakeSecret("123456:PUBLIC"),
        admin_bot_token=(FakeSecret(admin_bot_token) if admin_bot_token is not None else None),
        admin_bot_password_hash=(FakeSecret(password_hash) if password_hash is not None else None),
        admin_telegram_ids=admin_ids if admin_ids is not None else [999],
    )


async def test_admin_main_requires_admin_bot_token(monkeypatch) -> None:
    monkeypatch.setattr(admin_main, "get_settings", lambda: _settings(admin_bot_token=None))
    monkeypatch.setattr(admin_main, "configure_logging", lambda level: None)
    with pytest.raises(RuntimeError, match="ADMIN_BOT_TOKEN"):
        await admin_main.run()

    monkeypatch.setattr(admin_main, "get_settings", lambda: _settings(admin_bot_token="   "))
    with pytest.raises(RuntimeError, match="ADMIN_BOT_TOKEN"):
        await admin_main.run()


async def test_admin_main_requires_admin_ids(monkeypatch) -> None:
    monkeypatch.setattr(
        admin_main, "get_settings", lambda: _settings(admin_bot_token="admin-token", admin_ids=[])
    )
    monkeypatch.setattr(admin_main, "configure_logging", lambda level: None)
    with pytest.raises(RuntimeError, match="ADMIN_TELEGRAM_IDS"):
        await admin_main.run()


async def test_admin_main_requires_admin_password_hash(monkeypatch) -> None:
    monkeypatch.setattr(
        admin_main,
        "get_settings",
        lambda: _settings(admin_bot_token="admin-token", password_hash=None),
    )
    monkeypatch.setattr(admin_main, "configure_logging", lambda level: None)
    with pytest.raises(RuntimeError, match="ADMIN_BOT_PASSWORD_HASH"):
        await admin_main.run()

    monkeypatch.setattr(
        admin_main,
        "get_settings",
        lambda: _settings(admin_bot_token="admin-token", password_hash="   "),
    )
    with pytest.raises(RuntimeError, match="ADMIN_BOT_PASSWORD_HASH"):
        await admin_main.run()


async def test_admin_main_starts_polling_and_closes_resources(monkeypatch) -> None:
    events: list[str] = []
    created_tokens: list[str] = []
    broadcast = FakeBroadcastService(events)
    services = SimpleNamespace(
        verification_service=FakeVerificationService(events),
        broadcast_service=broadcast,
        database=FakeDatabase(events),
    )

    def fake_create_bot(token: str):
        created_tokens.append(token)
        return FakeBot(events, "admin_bot" if len(created_tokens) == 1 else "notifier_bot")

    def fake_dispatcher(app, notifier_bot):
        events.append("dispatcher")
        return FakeDispatcher(events)

    monkeypatch.setattr(
        admin_main,
        "get_settings",
        lambda: _settings(admin_bot_token="  admin-token  "),
    )
    monkeypatch.setattr(admin_main, "configure_logging", lambda level: None)
    monkeypatch.setattr(admin_main, "build_services", lambda settings: services)
    monkeypatch.setattr(admin_main, "create_bot", fake_create_bot)
    monkeypatch.setattr(admin_main, "create_admin_dispatcher", fake_dispatcher)

    await admin_main.run()

    assert created_tokens == ["admin-token", "123456:PUBLIC"]
    assert events == [
        "dispatcher",
        "expire",
        "cleanup",
        "recover",
        "polling",
        "db_dispose",
        "admin_bot_close",
        "notifier_bot_close",
    ]
    assert [bot.name for bot in broadcast.bots] == ["notifier_bot"]


async def test_admin_main_recovery_failure_does_not_block_polling(monkeypatch) -> None:
    events: list[str] = []
    created_tokens: list[str] = []
    broadcast = FakeBroadcastService(events, fail=True)
    services = SimpleNamespace(
        verification_service=FakeVerificationService(events),
        broadcast_service=broadcast,
        database=FakeDatabase(events),
    )

    def fake_create_bot(token: str):
        created_tokens.append(token)
        return FakeBot(events, "admin_bot" if len(created_tokens) == 1 else "notifier_bot")

    monkeypatch.setattr(
        admin_main,
        "get_settings",
        lambda: _settings(admin_bot_token="admin-token"),
    )
    monkeypatch.setattr(admin_main, "configure_logging", lambda level: None)
    monkeypatch.setattr(admin_main, "build_services", lambda settings: services)
    monkeypatch.setattr(admin_main, "create_bot", fake_create_bot)
    monkeypatch.setattr(
        admin_main,
        "create_admin_dispatcher",
        lambda app, notifier_bot: FakeDispatcher(events),
    )

    await admin_main.run()
    assert events == [
        "expire",
        "cleanup",
        "recover",
        "polling",
        "db_dispose",
        "admin_bot_close",
        "notifier_bot_close",
    ]
    assert [bot.name for bot in broadcast.bots] == ["notifier_bot"]
