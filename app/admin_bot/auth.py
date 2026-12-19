"""Admin Bot password authentication, sessions, and lockout state."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class AdminAuthError(Exception):
    """Base error for Admin Bot authentication."""


class AdminAuthLocked(AdminAuthError):
    """Raised when an admin identity is temporarily locked out."""


class AdminAuthNotConfigured(AdminAuthError):
    """Raised when no admin password hash is configured."""


class AdminAuthService:
    def __init__(
        self,
        settings: Settings,
        *,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        self._password_hash: str | None = (
            settings.admin_bot_password_hash.get_secret_value().strip()
            if settings.admin_bot_password_hash is not None
            else None
        )
        self._session_ttl = timedelta(minutes=settings.admin_bot_session_ttl_minutes)
        self._max_attempts = settings.admin_bot_max_login_attempts
        self._lockout_duration = timedelta(minutes=settings.admin_bot_lockout_minutes)
        self._hasher = PasswordHasher()
        self._now_provider = now_provider or (lambda: datetime.now(UTC))
        self._sessions: dict[int, datetime] = {}
        self._pending: set[int] = set()
        self._failed_attempts: dict[int, int] = {}
        self._locked_until: dict[int, datetime] = {}
        self._lock = asyncio.Lock()

    @property
    def configured(self) -> bool:
        return bool(self._password_hash)

    def reset_state(self) -> None:
        self._sessions.clear()
        self._pending.clear()
        self._failed_attempts.clear()
        self._locked_until.clear()

    def _now(self) -> datetime:
        return self._now_provider()

    @staticmethod
    def _lock_message(remaining: timedelta) -> str:
        minutes = max(1, int((remaining.total_seconds() + 59) // 60))
        return (
            f"Terlalu banyak percobaan login. Coba lagi dalam {minutes} menit."
        )

    def _lock_remaining_locked(self, telegram_id: int, now: datetime) -> timedelta:
        locked_until = self._locked_until.get(telegram_id)
        if locked_until is None:
            return timedelta(0)
        if locked_until <= now:
            self._locked_until.pop(telegram_id, None)
            self._failed_attempts.pop(telegram_id, None)
            return timedelta(0)
        return locked_until - now

    async def start_login(self, telegram_id: int) -> None:
        async with self._lock:
            now = self._now()
            remaining = self._lock_remaining_locked(telegram_id, now)
            if remaining:
                raise AdminAuthLocked(self._lock_message(remaining))
            if not self.configured:
                raise AdminAuthNotConfigured(
                    "Login admin belum dikonfigurasi. Hubungi operator."
                )
            self._pending.add(telegram_id)

    async def cancel_login(self, telegram_id: int) -> None:
        async with self._lock:
            self._pending.discard(telegram_id)

    async def is_pending_login(self, telegram_id: int) -> bool:
        async with self._lock:
            return telegram_id in self._pending

    async def is_authenticated(self, telegram_id: int) -> bool:
        async with self._lock:
            now = self._now()
            expires_at = self._sessions.get(telegram_id)
            if expires_at is None:
                return False
            if expires_at <= now:
                self._sessions.pop(telegram_id, None)
                return False
            return True

    async def logout(self, telegram_id: int) -> None:
        async with self._lock:
            self._sessions.pop(telegram_id, None)
            self._pending.discard(telegram_id)

    async def submit_password(self, telegram_id: int, password: str) -> tuple[bool, str]:
        async with self._lock:
            now = self._now()
            remaining = self._lock_remaining_locked(telegram_id, now)
            if remaining:
                self._pending.discard(telegram_id)
                return False, self._lock_message(remaining)
            if not self.configured:
                self._pending.discard(telegram_id)
                return False, "Login admin belum dikonfigurasi. Hubungi operator."
            if telegram_id not in self._pending:
                return False, "Sesi login tidak aktif. Kirim /login untuk masuk."
            valid = await asyncio.to_thread(self._verify_password, password)
            if valid:
                self._pending.discard(telegram_id)
                self._failed_attempts.pop(telegram_id, None)
                self._locked_until.pop(telegram_id, None)
                self._sessions[telegram_id] = now + self._session_ttl
                logger.info("admin_login_succeeded", extra={"telegram_id": telegram_id})
                return True, "Login berhasil."
            attempts = self._failed_attempts.get(telegram_id, 0) + 1
            self._failed_attempts[telegram_id] = attempts
            if attempts >= self._max_attempts:
                self._failed_attempts[telegram_id] = 0
                self._locked_until[telegram_id] = now + self._lockout_duration
                self._pending.discard(telegram_id)
                logger.warning(
                    "admin_login_locked",
                    extra={"telegram_id": telegram_id, "attempts": attempts},
                )
                return False, (
                    "Terlalu banyak percobaan login. Login dikunci selama "
                    f"{int(self._lockout_duration.total_seconds() // 60)} menit."
                )
            remaining_attempts = self._max_attempts - attempts
            logger.info(
                "admin_login_failed",
                extra={"telegram_id": telegram_id, "attempts": attempts},
            )
            return False, f"Kata sandi salah. Sisa percobaan: {remaining_attempts}."

    def _verify_password(self, password: str) -> bool:
        if not self._password_hash:
            return False
        try:
            return self._hasher.verify(self._password_hash, password)
        except (Argon2Error, ValueError, TypeError):
            return False
        except Exception:  # noqa: BLE001 - fail closed without logging password
            logger.exception("admin_password_verify_failed")
            return False
