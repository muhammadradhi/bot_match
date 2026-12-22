"""Campus Outfit student verification workflow.

Evidence is stored only in private temporary storage while a submission is
pending. On approval, rejection, expiry, or cleanup the stored copy is
deleted. Telegram file identifiers and evidence contents are never logged.

Lifecycle ordering is deliberate: a decision is committed before evidence is
deleted, and the storage reference is cleared in a second transaction only
after the storage layer confirms deletion. If deletion fails the reference is
kept so a later cleanup pass can retry.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.constants import AccountStatus, VerificationStatus
from app.core.exceptions import (
    AccountInactive,
    AdminRequired,
    UserNotFound,
    ValidationError,
    VerificationAlreadyDecided,
    VerificationConsentRequired,
    VerificationNotFound,
    VerificationPending,
    VerificationRequired,
    VerificationStorageError,
)
from app.core.logging import get_logger
from app.database.models import CampusOutfitVerification
from app.integrations.storage.base import PrivateStorage
from app.modules.verification.repository import VerificationRepository
from app.modules.verification.schemas import (
    CampusOutfitDecisionResult,
    CampusOutfitReviewDetail,
    PendingCampusOutfitReview,
    VerificationStatusView,
    normalize_rejection_reason,
)

logger = get_logger(__name__)

_DEFAULT_REJECTION_REASON = (
    "Pengajuan Campus Outfit tidak memenuhi ketentuan verifikasi."
)
_EXPIRED_REJECTION_REASON = (
    "Pengajuan Campus Outfit kedaluwarsa sebelum ditinjau. Silakan ajukan ulang."
)

_JPEG_MAGIC = b"\xff\xd8\xff"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _is_supported_image(content: bytes) -> bool:
    if content.startswith(_JPEG_MAGIC) or content.startswith(_PNG_MAGIC):
        return True
    return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"


class VerificationService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        storage: PrivateStorage,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._storage = storage

    def _validate_photo(self, content: bytes) -> None:
        if not content:
            raise ValidationError("Foto Campus Outfit tidak boleh kosong.")
        if len(content) > self._settings.campus_outfit_max_photo_bytes:
            raise ValidationError("Ukuran foto Campus Outfit terlalu besar.")
        if not _is_supported_image(content):
            raise ValidationError(
                "Foto Campus Outfit harus berupa gambar JPG, PNG, atau WEBP."
            )

    async def _delete_evidence(self, key: str | None) -> bool:
        if not key:
            return True
        try:
            return bool(await self._storage.delete(key))
        except Exception:  # noqa: BLE001 - storage boundary; never log content
            logger.warning(
                "campus_outfit_evidence_delete_failed",
                extra={"storage_key": key},
            )
            return False

    async def _clear_storage_key(self, verification_id: int, key: str) -> bool:
        """Clear the storage reference in a fresh transaction after deletion."""
        try:
            async with self._session_factory() as session:
                async with session.begin():
                    repo = VerificationRepository(session)
                    row = await repo.get_by_id(verification_id, for_update=True)
                    if row is not None and row.storage_key == key:
                        row.storage_key = None
        except Exception:  # noqa: BLE001 - retryable; keep reference on failure
            logger.warning(
                "campus_outfit_storage_key_clear_failed",
                extra={"verification_id": verification_id, "storage_key": key},
            )
            return False
        return True

    async def require_approved(self, user_id: int) -> None:
        async with self._session_factory() as session:
            approved = await VerificationRepository(session).is_approved(user_id)
        if not approved:
            raise VerificationRequired(
                "Akun kamu belum terverifikasi Campus Outfit."
            )

    async def is_approved(self, user_id: int) -> bool:
        async with self._session_factory() as session:
            return await VerificationRepository(session).is_approved(user_id)

    async def expire_stale_pending(self, *, user_id: int | None = None) -> int:
        now = datetime.now(UTC)
        cutoff = now - timedelta(hours=self._settings.campus_outfit_pending_ttl_hours)
        expired: list[tuple[int, str | None]] = []
        async with self._session_factory() as session:
            async with session.begin():
                repo = VerificationRepository(session)
                rows = await repo.list_pending_before(cutoff, user_id=user_id)
                for row in rows:
                    row.status = VerificationStatus.REJECTED.value
                    row.decided_at = now
                    row.rejection_reason = _EXPIRED_REJECTION_REASON
                    row.updated_at = now
                    expired.append((row.id, row.storage_key))
        # Statuses are committed before any evidence is touched.
        for verification_id, key in expired:
            if key and await self._delete_evidence(key):
                await self._clear_storage_key(verification_id, key)
            logger.info(
                "campus_outfit_verification_expired",
                extra={"verification_id": verification_id},
            )
        return len(expired)

    async def cleanup_evidence(self, limit: int = 100) -> int:
        async with self._session_factory() as session:
            repo = VerificationRepository(session)
            rows = await repo.list_decided_with_evidence(limit)
            candidates = [(row.id, row.storage_key) for row in rows if row.storage_key]
        deleted = 0
        for verification_id, key in candidates:
            assert key is not None
            if await self._delete_evidence(key):
                await self._clear_storage_key(verification_id, key)
                deleted += 1
        if deleted:
            logger.info("campus_outfit_evidence_cleanup", extra={"deleted": deleted})
        return deleted

    async def get_status(self, user_id: int) -> VerificationStatusView | None:
        # Expire first so a just-expired submission is cleaned in this call.
        await self.expire_stale_pending(user_id=user_id)
        await self.cleanup_evidence()
        async with self._session_factory() as session:
            latest = await VerificationRepository(session).get_latest(user_id)
            if latest is None:
                return None
            return VerificationStatusView(
                status=latest.status,
                submitted_at=latest.submitted_at,
                decided_at=latest.decided_at,
                rejection_reason=latest.rejection_reason,
                verification_id=latest.id,
            )

    async def submit_campus_outfit(
        self,
        user_id: int,
        photo_content: bytes,
        *,
        consent: bool,
        now: datetime | None = None,
    ) -> VerificationStatusView:
        if not consent:
            raise VerificationConsentRequired(
                "Kamu harus memberikan persetujuan sebelum mengirim foto Campus Outfit."
            )
        self._validate_photo(photo_content)
        timestamp = now or datetime.now(UTC)

        # Reject and clean stale submissions before evaluating a new one.
        await self.expire_stale_pending(user_id=user_id)

        stored_key: str | None = None
        try:
            async with self._session_factory() as session:
                async with session.begin():
                    repo = VerificationRepository(session)
                    user = await repo.lock_user(user_id)
                    if user is None:
                        raise UserNotFound("Akun tidak ditemukan.")
                    if user.account_status != AccountStatus.ACTIVE:
                        raise AccountInactive("Akun kamu sedang tidak aktif.")
                    if await repo.is_approved(user_id):
                        raise ValidationError("Akun kamu sudah terverifikasi.")

                    pending = await repo.get_pending_for_user(user_id)
                    if pending is not None:
                        raise VerificationPending(
                            "Pengajuan Campus Outfit kamu masih dalam pemeriksaan."
                        )

                    try:
                        stored_key = await self._storage.save(photo_content)
                    except Exception as exc:  # noqa: BLE001 - do not leak internals
                        raise VerificationStorageError(
                            "Foto Campus Outfit gagal disimpan sementara. Coba lagi."
                        ) from exc

                    verification = CampusOutfitVerification(
                        user_id=user_id,
                        status=VerificationStatus.PENDING_REVIEW.value,
                        storage_key=stored_key,
                        consent_at=timestamp,
                        submitted_at=timestamp,
                    )
                    await repo.add(verification)
                    verification_id = verification.id
        except Exception:
            if stored_key is not None:
                await self._delete_evidence(stored_key)
            raise

        logger.info(
            "campus_outfit_submitted",
            extra={"verification_id": verification_id, "user_id": user_id},
        )
        return VerificationStatusView(
            status=VerificationStatus.PENDING_REVIEW.value,
            submitted_at=timestamp,
            decided_at=None,
            rejection_reason=None,
            verification_id=verification_id,
        )

    def _require_admin(self, admin_telegram_id: int) -> None:
        if not self._settings.is_admin(admin_telegram_id):
            raise AdminRequired("Fitur ini hanya untuk admin.")

    async def list_pending_for_review(
        self, admin_telegram_id: int, limit: int = 20, offset: int = 0
    ) -> list[PendingCampusOutfitReview]:
        self._require_admin(admin_telegram_id)
        await self.expire_stale_pending()
        await self.cleanup_evidence()
        async with self._session_factory() as session:
            repo = VerificationRepository(session)
            rows = await repo.list_pending(limit, offset)
            views: list[PendingCampusOutfitReview] = []
            for row in rows:
                user = await repo.get_user(row.user_id)
                if user is None or not row.storage_key:
                    continue
                views.append(
                    PendingCampusOutfitReview(
                        verification_id=row.id,
                        user_id=row.user_id,
                        telegram_id=user.telegram_id,
                        submitted_at=row.submitted_at,
                        storage_key=row.storage_key,
                    )
                )
            return views

    async def count_pending_for_review(self, admin_telegram_id: int) -> int:
        self._require_admin(admin_telegram_id)
        await self.expire_stale_pending()
        async with self._session_factory() as session:
            return await VerificationRepository(session).count_pending()

    async def get_review_detail(
        self, admin_telegram_id: int, verification_id: int
    ) -> CampusOutfitReviewDetail:
        self._require_admin(admin_telegram_id)
        await self.expire_stale_pending()
        async with self._session_factory() as session:
            repo = VerificationRepository(session)
            row = await repo.get_by_id(verification_id)
            if row is None:
                raise VerificationNotFound("Pengajuan Campus Outfit tidak ditemukan.")
            user = await repo.get_user(row.user_id)
            if user is None:
                raise UserNotFound("Akun tidak ditemukan.")
            return CampusOutfitReviewDetail(
                verification_id=row.id,
                user_id=row.user_id,
                telegram_id=user.telegram_id,
                status=row.status,
                submitted_at=row.submitted_at,
                decided_at=row.decided_at,
                rejection_reason=row.rejection_reason,
                reviewed_by_admin_telegram_id=row.reviewed_by_admin_telegram_id,
                has_evidence=bool(row.storage_key),
            )

    async def load_evidence(
        self, admin_telegram_id: int, verification_id: int
    ) -> bytes:
        self._require_admin(admin_telegram_id)
        async with self._session_factory() as session:
            row = await VerificationRepository(session).get_by_id(verification_id)
        if row is None:
            raise VerificationNotFound("Pengajuan Campus Outfit tidak ditemukan.")
        if not row.storage_key:
            raise VerificationStorageError("Bukti foto tidak tersedia.")
        try:
            return await self._storage.load(row.storage_key)
        except Exception as exc:  # noqa: BLE001 - storage boundary
            logger.warning(
                "campus_outfit_evidence_load_failed",
                extra={"verification_id": verification_id},
            )
            raise VerificationStorageError("Bukti foto gagal dimuat.") from exc

    async def decide(
        self,
        verification_id: int,
        admin_telegram_id: int,
        *,
        approve: bool,
        reason: str | None = None,
    ) -> CampusOutfitDecisionResult:
        self._require_admin(admin_telegram_id)
        if approve:
            rejection_reason: str | None = None
        else:
            try:
                rejection_reason = (
                    normalize_rejection_reason(reason) or _DEFAULT_REJECTION_REASON
                )
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc

        now = datetime.now(UTC)
        telegram_id: int
        user_id: int
        storage_key: str | None
        async with self._session_factory() as session:
            async with session.begin():
                repo = VerificationRepository(session)
                verification = await repo.get_by_id(verification_id, for_update=True)
                if verification is None:
                    raise VerificationNotFound("Pengajuan Campus Outfit tidak ditemukan.")
                if verification.status != VerificationStatus.PENDING_REVIEW.value:
                    raise VerificationAlreadyDecided(
                        "Pengajuan Campus Outfit sudah ditinjau."
                    )
                user = await repo.get_user(verification.user_id)
                if user is None:
                    raise UserNotFound("Akun tidak ditemukan.")
                user_id = user.id
                telegram_id = user.telegram_id
                verification.status = (
                    VerificationStatus.APPROVED.value
                    if approve
                    else VerificationStatus.REJECTED.value
                )
                verification.decided_at = now
                verification.reviewed_by_admin_telegram_id = admin_telegram_id
                verification.rejection_reason = rejection_reason
                verification.updated_at = now
                storage_key = verification.storage_key
            # Decision is committed before evidence deletion is attempted.

        evidence_deleted = True
        if storage_key:
            evidence_deleted = await self._delete_evidence(storage_key)
            if evidence_deleted:
                await self._clear_storage_key(verification_id, storage_key)

        logger.info(
            "campus_outfit_verification_decided",
            extra={
                "verification_id": verification_id,
                "admin_telegram_id": admin_telegram_id,
                "status": VerificationStatus.APPROVED.value
                if approve
                else VerificationStatus.REJECTED.value,
                "evidence_deleted": evidence_deleted,
            },
        )
        return CampusOutfitDecisionResult(
            verification_id=verification_id,
            user_id=user_id,
            telegram_id=telegram_id,
            status=VerificationStatus.APPROVED.value
            if approve
            else VerificationStatus.REJECTED.value,
            rejection_reason=rejection_reason,
            evidence_deleted=evidence_deleted,
        )
