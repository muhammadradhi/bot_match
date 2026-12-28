from __future__ import annotations

from types import SimpleNamespace

import app.main as main_module


class FakeToken:
    def __init__(self, value: str = "123456:TEST-TOKEN") -> None:
        self.value = value

    def get_secret_value(self) -> str:
        return self.value


class FakeVerificationService:
    def __init__(self, events: list[str], *, fail_expire: bool = False) -> None:
        self.events = events
        self.fail_expire = fail_expire

    async def expire_stale_pending(self) -> int:
        self.events.append("expire")
        if self.fail_expire:
            raise RuntimeError("expire failed")
        return 0

    async def cleanup_evidence(self) -> int:
        self.events.append("cleanup")
        return 0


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
    async def dispose(self) -> None:
        return None


class FakeBotSession:
    def __init__(self) -> None:
        self.closed = False

    async def close(self) -> None:
        self.closed = True


class FakeBot:
    def __init__(self) -> None:
        self.session = FakeBotSession()


class FakeDispatcher:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def resolve_used_update_types(self) -> list[str]:
        return []

    async def start_polling(self, bot, allowed_updates=None) -> None:
        self.events.append("polling")


def _fake_settings() -> SimpleNamespace:
    return SimpleNamespace(
        app_env="test",
        log_level="INFO",
        admin_telegram_ids=[],
        campus_outfit_pending_ttl_hours=72,
        bot_token=FakeToken(),
    )


async def test_startup_runs_expiry_and_cleanup_before_polling(monkeypatch) -> None:
    events: list[str] = []
    verification = FakeVerificationService(events)
    broadcast = FakeBroadcastService(events)
    services = SimpleNamespace(
        verification_service=verification,
        broadcast_service=broadcast,
        database=FakeDatabase(),
    )
    bot = FakeBot()
    dispatcher = FakeDispatcher(events)

    monkeypatch.setattr(main_module, "get_settings", _fake_settings)
    monkeypatch.setattr(main_module, "configure_logging", lambda level: None)
    monkeypatch.setattr(main_module, "build_services", lambda settings: services)
    monkeypatch.setattr(main_module, "create_bot", lambda token: bot)
    monkeypatch.setattr(main_module, "create_dispatcher", lambda app: dispatcher)

    await main_module.run()
    assert events == ["expire", "cleanup", "recover", "polling"]
    assert broadcast.bots == [bot]


async def test_startup_cleanup_runs_even_if_expiry_fails(monkeypatch) -> None:
    events: list[str] = []
    verification = FakeVerificationService(events, fail_expire=True)
    broadcast = FakeBroadcastService(events)
    services = SimpleNamespace(
        verification_service=verification,
        broadcast_service=broadcast,
        database=FakeDatabase(),
    )
    dispatcher = FakeDispatcher(events)

    monkeypatch.setattr(main_module, "get_settings", _fake_settings)
    monkeypatch.setattr(main_module, "configure_logging", lambda level: None)
    monkeypatch.setattr(main_module, "build_services", lambda settings: services)
    monkeypatch.setattr(main_module, "create_bot", lambda token: FakeBot())
    monkeypatch.setattr(main_module, "create_dispatcher", lambda app: dispatcher)

    await main_module.run()
    assert events == ["expire", "cleanup", "recover", "polling"]
    assert len(broadcast.bots) == 1


async def test_startup_injects_and_closes_optional_admin_notifier(monkeypatch) -> None:
    events: list[str] = []
    broadcast = FakeBroadcastService(events)
    services = SimpleNamespace(
        verification_service=FakeVerificationService(events),
        broadcast_service=broadcast,
        database=FakeDatabase(),
    )
    bot = FakeBot()
    admin_bot = FakeBot()
    dispatcher = FakeDispatcher(events)
    tokens: list[str] = []
    captured: dict[str, object] = {}

    def create_bot(token: str) -> FakeBot:
        tokens.append(token)
        return admin_bot if token == "999:ADMIN-TOKEN" else bot

    def create_dispatcher(app, *, admin_notifier_bot=None):
        captured["app"] = app
        captured["admin_notifier_bot"] = admin_notifier_bot
        return dispatcher

    settings = _fake_settings()
    settings.admin_telegram_ids = [123]
    settings.admin_bot_token = FakeToken("999:ADMIN-TOKEN")
    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(main_module, "configure_logging", lambda level: None)
    monkeypatch.setattr(main_module, "build_services", lambda _settings: services)
    monkeypatch.setattr(main_module, "create_bot", create_bot)
    monkeypatch.setattr(main_module, "create_dispatcher", create_dispatcher)

    await main_module.run()
    assert tokens == ["123456:TEST-TOKEN", "999:ADMIN-TOKEN"]
    assert captured == {"app": services, "admin_notifier_bot": admin_bot}
    assert broadcast.bots == [bot]
    assert bot.session.closed is True
    assert admin_bot.session.closed is True


async def test_startup_skips_admin_notifier_without_token(monkeypatch) -> None:
    events: list[str] = []
    broadcast = FakeBroadcastService(events)
    services = SimpleNamespace(
        verification_service=FakeVerificationService(events),
        broadcast_service=broadcast,
        database=FakeDatabase(),
    )
    bot = FakeBot()
    dispatcher = FakeDispatcher(events)
    tokens: list[str] = []
    captured: dict[str, object] = {}

    def create_bot(token: str) -> FakeBot:
        tokens.append(token)
        return bot

    def create_dispatcher(app, *, admin_notifier_bot=None):
        captured["admin_notifier_bot"] = admin_notifier_bot
        return dispatcher

    settings = _fake_settings()
    settings.admin_telegram_ids = [123]
    settings.admin_bot_token = None
    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(main_module, "configure_logging", lambda level: None)
    monkeypatch.setattr(main_module, "build_services", lambda _settings: services)
    monkeypatch.setattr(main_module, "create_bot", create_bot)
    monkeypatch.setattr(main_module, "create_dispatcher", create_dispatcher)

    await main_module.run()
    assert tokens == ["123456:TEST-TOKEN"]
    assert captured == {"admin_notifier_bot": None}
    assert bot.session.closed is True


async def test_startup_recovery_failure_does_not_block_polling(monkeypatch) -> None:
    events: list[str] = []
    broadcast = FakeBroadcastService(events, fail=True)
    services = SimpleNamespace(
        verification_service=FakeVerificationService(events),
        broadcast_service=broadcast,
        database=FakeDatabase(),
    )
    bot = FakeBot()
    dispatcher = FakeDispatcher(events)

    monkeypatch.setattr(main_module, "get_settings", _fake_settings)
    monkeypatch.setattr(main_module, "configure_logging", lambda level: None)
    monkeypatch.setattr(main_module, "build_services", lambda settings: services)
    monkeypatch.setattr(main_module, "create_bot", lambda token: bot)
    monkeypatch.setattr(main_module, "create_dispatcher", lambda app: dispatcher)

    await main_module.run()
    assert events == ["expire", "cleanup", "recover", "polling"]
