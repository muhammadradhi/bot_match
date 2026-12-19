from __future__ import annotations

from types import SimpleNamespace

import app.main as main_module


class FakeToken:
    def get_secret_value(self) -> str:
        return "123456:TEST-TOKEN"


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


class FakeDatabase:
    async def dispose(self) -> None:
        return None


class FakeBotSession:
    async def close(self) -> None:
        return None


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
    services = SimpleNamespace(
        verification_service=verification,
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
    assert events == ["expire", "cleanup", "polling"]


async def test_startup_cleanup_runs_even_if_expiry_fails(monkeypatch) -> None:
    events: list[str] = []
    verification = FakeVerificationService(events, fail_expire=True)
    services = SimpleNamespace(
        verification_service=verification,
        database=FakeDatabase(),
    )
    dispatcher = FakeDispatcher(events)

    monkeypatch.setattr(main_module, "get_settings", _fake_settings)
    monkeypatch.setattr(main_module, "configure_logging", lambda level: None)
    monkeypatch.setattr(main_module, "build_services", lambda settings: services)
    monkeypatch.setattr(main_module, "create_bot", lambda token: FakeBot())
    monkeypatch.setattr(main_module, "create_dispatcher", lambda app: dispatcher)

    await main_module.run()
    assert events == ["expire", "cleanup", "polling"]
