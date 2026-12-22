from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from argon2 import PasswordHasher

from app.admin_bot.auth import AdminAuthLocked, AdminAuthNotConfigured, AdminAuthService
from app.core.config import Settings

PASSWORD = "correct-admin-password"
HASH = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)


def _settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "bot_token": "123:TEST",
        "database_url": "postgresql+asyncpg://localhost/test",
        "admin_bot_password_hash": HASH,
        "admin_bot_session_ttl_minutes": 15,
        "admin_bot_max_login_attempts": 3,
        "admin_bot_lockout_minutes": 5,
    }
    values.update(overrides)
    return Settings(**values)


async def test_password_login_session_expiry_and_logout() -> None:
    now = [datetime(2026, 1, 1, 12, 0, tzinfo=UTC)]
    service = AdminAuthService(_settings(), now_provider=lambda: now[0])

    assert not await service.is_authenticated(1)
    await service.start_login(1)
    assert await service.is_pending_login(1)
    ok, message = await service.submit_password(1, PASSWORD)
    assert ok and message == "Login berhasil."
    assert not await service.is_pending_login(1)
    assert await service.is_authenticated(1)

    now[0] += timedelta(minutes=15)
    assert not await service.is_authenticated(1)

    await service.start_login(1)
    ok, _ = await service.submit_password(1, PASSWORD)
    assert ok
    await service.logout(1)
    assert not await service.is_authenticated(1)


async def test_wrong_password_lockout_and_expiry() -> None:
    now = [datetime(2026, 1, 1, 12, 0, tzinfo=UTC)]
    service = AdminAuthService(_settings(), now_provider=lambda: now[0])

    await service.start_login(2)
    for remaining in (2, 1):
        ok, message = await service.submit_password(2, "wrong-password")
        assert not ok
        assert f"Sisa percobaan: {remaining}" in message
    ok, message = await service.submit_password(2, "wrong-password")
    assert not ok
    assert "dikunci" in message

    with pytest.raises(AdminAuthLocked):
        await service.start_login(2)
    now[0] += timedelta(minutes=5)
    await service.start_login(2)
    ok, _ = await service.submit_password(2, PASSWORD)
    assert ok


async def test_logout_only_ends_current_admin_session() -> None:
    service = AdminAuthService(_settings())
    for telegram_id in (4, 5):
        await service.start_login(telegram_id)
        ok, _ = await service.submit_password(telegram_id, PASSWORD)
        assert ok
    await service.logout(4)
    assert not await service.is_authenticated(4)
    assert await service.is_authenticated(5)


async def test_cancel_login_and_unconfigured_service() -> None:
    service = AdminAuthService(_settings(admin_bot_password_hash=""))
    assert not service.configured
    with pytest.raises(AdminAuthNotConfigured):
        await service.start_login(3)

    configured = AdminAuthService(_settings())
    await configured.start_login(3)
    await configured.cancel_login(3)
    ok, message = await configured.submit_password(3, PASSWORD)
    assert not ok
    assert "tidak aktif" in message
