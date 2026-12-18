"""Authentication workflows: account lookup, email OTP, account deletion."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import AccountStatus
from app.core.exceptions import (
    AccountInactive,
    EmailAlreadyRegistered,
    EmailDeliveryError,
    EmailDomainNotAllowed,
    EmailNotVerified,
    InvalidOtp,
    OtpRequestTooSoon,
    RateLimitExceeded,
    UserNotFound,
    ValidationError,
)
from app.core.logging import get_logger
from app.core.security import generate_otp, hash_otp, verify_otp_hash
from app.database.models import EmailVerification, User
from app.integrations.email.base import EmailSender
from app.modules.authentication.repository import AuthenticationRepository
from app.modules.authentication.schemas import EmailSubmission, OtpSubmission

logger = get_logger(__name__)


class AuthenticationService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        email_sender: EmailSender,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._email_sender = email_sender

    async def get_or_create_user(self, telegram_id: int) -> User:
        async with self._session_factory() as session:
            async with session.begin():
                repo = AuthenticationRepository(session)
                return await repo.get_or_create_user(telegram_id)

    async def get_user_by_telegram_id(self, telegram_id: int) -> User | None:
        async with self._session_factory() as session:
            repo = AuthenticationRepository(session)
            return await repo.get_user_by_telegram_id(telegram_id)

    async def get_user_by_id(self, user_id: int) -> User | None:
        async with self._session_factory() as session:
            repo = AuthenticationRepository(session)
            return await repo.get_user_by_id(user_id)

    async def request_email_verification(self, telegram_id: int, raw_email: str) -> None:
        try:
            email = str(EmailSubmission(email=raw_email).email)
        except PydanticValidationError as exc:
            raise ValidationError("Format email tidak valid.") from exc

        domain = email.rsplit("@", 1)[-1].lower()
        if domain not in self._settings.allowed_email_domains:
            raise EmailDomainNotAllowed("Email harus menggunakan domain kampus yang diizinkan.")

        now = datetime.now(UTC)
        verification_id: int
        otp: str

        async with self._session_factory() as session:
            async with session.begin():
                repo = AuthenticationRepository(session)
                user = await repo.get_user_by_telegram_id(telegram_id, for_update=True)
                if user is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                if user.account_status != AccountStatus.ACTIVE:
                    raise AccountInactive("Akun kamu sedang tidak aktif.")
                if user.email_verified:
                    raise ValidationError("Email kamu sudah terverifikasi.")

                existing = await repo.get_user_by_email(email)
                if existing is not None and existing.id != user.id:
                    raise EmailAlreadyRegistered("Email sudah terdaftar pada akun lain.")

                latest = await repo.get_latest_verification(user.id)
                cooldown = timedelta(seconds=self._settings.otp_resend_cooldown_seconds)
                if latest is not None and latest.created_at + cooldown > now:
                    wait = int((latest.created_at + cooldown - now).total_seconds()) + 1
                    raise OtpRequestTooSoon(f"Tunggu {wait} detik sebelum meminta kode baru.")

                since = now - timedelta(hours=1)
                recent_requests = await repo.count_verifications_since(user.id, since)
                if recent_requests >= self._settings.otp_max_requests_per_hour:
                    raise RateLimitExceeded(
                        "Terlalu banyak permintaan kode verifikasi. Coba lagi nanti."
                    )

                await repo.invalidate_active_verifications(user.id, now)

                otp = generate_otp()
                verification = EmailVerification(
                    user_id=user.id,
                    email=email,
                    otp_hash=hash_otp(self._settings.secret_key.get_secret_value(), user.id, otp),
                    expires_at=now + timedelta(seconds=self._settings.otp_ttl_seconds),
                    attempts=0,
                    consumed_at=None,
                )
                await repo.add_verification(verification)
                verification_id = verification.id

        try:
            await self._email_sender.send_otp(
                to_email=email,
                otp=otp,
                expires_in_seconds=self._settings.otp_ttl_seconds,
            )
        except EmailDeliveryError:
            await self._invalidate_verification(verification_id)
            logger.error("otp_email_delivery_failed", extra={"verification_id": verification_id})
            raise

        logger.info(
            "otp_email_sent", extra={"verification_id": verification_id, "user_id": user.id}
        )

    async def _invalidate_verification(self, verification_id: int) -> None:
        async with self._session_factory() as session:
            async with session.begin():
                verification = await session.get(EmailVerification, verification_id)
                if verification is not None and verification.consumed_at is None:
                    verification.consumed_at = datetime.now(UTC)

    async def verify_email(self, telegram_id: int, raw_otp: str) -> User:
        try:
            otp = OtpSubmission(otp=raw_otp).otp
        except PydanticValidationError as exc:
            raise InvalidOtp("Kode OTP harus 6 digit angka.") from exc

        now = datetime.now(UTC)
        error: Exception | None = None
        user: User | None = None

        async with self._session_factory() as session:
            try:
                async with session.begin():
                    repo = AuthenticationRepository(session)
                    user = await repo.get_user_by_telegram_id(telegram_id)
                    if user is None:
                        raise UserNotFound("Akun tidak ditemukan.")
                    if user.account_status != AccountStatus.ACTIVE:
                        raise AccountInactive("Akun kamu sedang tidak aktif.")

                    verification = await repo.get_latest_active_verification(user.id)
                    if verification is None:
                        error = InvalidOtp(
                            "Kode verifikasi tidak ditemukan atau sudah kedaluwarsa."
                        )
                    elif verification.expires_at <= now:
                        verification.consumed_at = now
                        error = InvalidOtp("Kode verifikasi sudah kedaluwarsa.")
                    elif verification.attempts >= self._settings.otp_max_attempts:
                        verification.consumed_at = now
                        error = InvalidOtp(
                            "Batas percobaan habis. Silakan minta kode verifikasi baru."
                        )
                    elif not verify_otp_hash(
                        self._settings.secret_key.get_secret_value(),
                        user.id,
                        otp,
                        verification.otp_hash,
                    ):
                        verification.attempts += 1
                        if verification.attempts >= self._settings.otp_max_attempts:
                            verification.consumed_at = now
                            error = InvalidOtp(
                                "Batas percobaan habis. Silakan minta kode verifikasi baru."
                            )
                        else:
                            remaining = self._settings.otp_max_attempts - verification.attempts
                            error = InvalidOtp(f"Kode OTP salah. Sisa percobaan: {remaining}.")
                    else:
                        existing = await repo.get_user_by_email(verification.email)
                        if existing is not None and existing.id != user.id:
                            verification.consumed_at = now
                            error = EmailAlreadyRegistered("Email sudah terdaftar pada akun lain.")
                        else:
                            verification.consumed_at = now
                            await repo.invalidate_active_verifications(
                                user.id, now, exclude_id=verification.id
                            )
                            user.email = verification.email
                            user.email_verified = True
                            await session.flush()
            except IntegrityError as exc:
                raise EmailAlreadyRegistered("Email sudah terdaftar pada akun lain.") from exc

        if error is not None:
            raise error
        if user is None:
            raise UserNotFound("Akun tidak ditemukan.")
        logger.info("email_verified", extra={"user_id": user.id})
        return user

    async def delete_account(self, telegram_id: int) -> None:
        async with self._session_factory() as session:
            async with session.begin():
                repo = AuthenticationRepository(session)
                user = await repo.get_user_by_telegram_id(telegram_id)
                if user is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                user_id = user.id
                await repo.delete_user(user_id)
        logger.info("account_deleted", extra={"user_id": user_id})

    async def require_verified_user(self, telegram_id: int) -> User:
        user = await self.get_user_by_telegram_id(telegram_id)
        if user is None:
            raise UserNotFound("Akun tidak ditemukan.")
        if user.account_status != AccountStatus.ACTIVE:
            raise AccountInactive("Akun kamu sedang tidak aktif.")
        if not user.email_verified:
            raise EmailNotVerified("Email belum terverifikasi.")
        return user
