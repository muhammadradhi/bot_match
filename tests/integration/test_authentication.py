from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, or_, select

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
from app.database.models import (
    Block,
    CampusOutfitVerification,
    DiscoveryFilter,
    Like,
    Match,
    Pass,
    Profile,
    Report,
    User,
)
from app.modules.verification.repository import VerificationRepository
from app.modules.verification.service import VerificationService
from tests.conftest import ADMIN_TELEGRAM_ID, VALID_PHOTO_BYTES


async def test_get_or_create_user_is_idempotent(auth_service) -> None:
    first = await auth_service.get_or_create_user(1001)
    second = await auth_service.get_or_create_user(1001)
    assert first.id == second.id
    assert first.account_status == "active"
    assert first.email is None
    assert first.email_verified is False


async def test_telegram_username_normalized_and_updated(auth_service) -> None:
    await auth_service.get_or_create_user(1010)
    updated = await auth_service.update_telegram_username(1010, "  @Student_01 ")
    assert updated is not None
    assert updated.telegram_username == "student_01"

    invalid = await auth_service.update_telegram_username(1010, "bad name")
    assert invalid is not None
    assert invalid.telegram_username is None


async def test_submit_campus_outfit_requires_consent_and_valid_image(
    verification_service, auth_service, database, storage, settings
) -> None:
    user = await auth_service.get_or_create_user(1002)
    with pytest.raises(VerificationConsentRequired):
        await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=False)
    with pytest.raises(ValidationError):
        await verification_service.submit_campus_outfit(user.id, b"not an image", consent=True)

    small_settings = settings.model_copy(update={"campus_outfit_max_photo_bytes": 8})
    small_service = VerificationService(database.session_factory, small_settings, storage)
    with pytest.raises(ValidationError):
        await small_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)

    async with database.session_factory() as session:
        assert await VerificationRepository(session).get_latest(user.id) is None
    assert list(storage._root.iterdir()) == []


async def test_campus_outfit_submission_pending_approval_and_evidence_deletion(
    verification_service, auth_service, database, storage
) -> None:
    user = await auth_service.get_or_create_user(1003)
    view = await verification_service.submit_campus_outfit(
        user.id, VALID_PHOTO_BYTES, consent=True
    )
    assert view.status == "PENDING_REVIEW"
    assert view.submitted_at is not None

    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(user.id)
    assert row is not None
    assert row.storage_key is not None
    evidence = storage._root / row.storage_key
    assert evidence.exists()
    assert evidence.stat().st_mode & 0o777 == 0o600
    assert storage._root.stat().st_mode & 0o777 == 0o700

    with pytest.raises(VerificationPending):
        await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)

    pending = await verification_service.list_pending_for_review(ADMIN_TELEGRAM_ID)
    assert [item.verification_id for item in pending] == [row.id]

    result = await verification_service.decide(
        row.id, ADMIN_TELEGRAM_ID, approve=True
    )
    assert result.status == "APPROVED"
    assert result.evidence_deleted is True
    assert not evidence.exists()
    assert await verification_service.is_approved(user.id) is True
    status = await verification_service.get_status(user.id)
    assert status is not None and status.status == "APPROVED"

    with pytest.raises(VerificationAlreadyDecided):
        await verification_service.decide(row.id, ADMIN_TELEGRAM_ID, approve=False)


async def test_campus_outfit_admin_authorization_and_missing_submission(
    verification_service, auth_service
) -> None:
    user = await auth_service.get_or_create_user(1004)
    with pytest.raises(AdminRequired):
        await verification_service.list_pending_for_review(user.telegram_id)
    with pytest.raises(AdminRequired):
        await verification_service.decide(1, user.telegram_id, approve=True)
    with pytest.raises(VerificationNotFound):
        await verification_service.decide(999999, ADMIN_TELEGRAM_ID, approve=True)


async def test_campus_outfit_rejection_reason_and_resubmission(
    verification_service, auth_service, database, storage
) -> None:
    user = await auth_service.get_or_create_user(1005)
    await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)
    async with database.session_factory() as session:
        first = await VerificationRepository(session).get_pending_for_user(user.id)
    assert first is not None and first.storage_key is not None
    first_key = first.storage_key

    result = await verification_service.decide(
        first.id, ADMIN_TELEGRAM_ID, approve=False, reason="  Foto buram  "
    )
    assert result.status == "REJECTED"
    assert result.rejection_reason == "Foto buram"
    assert not (storage._root / first_key).exists()
    status = await verification_service.get_status(user.id)
    assert status is not None
    assert status.status == "REJECTED"
    assert status.rejection_reason == "Foto buram"

    with pytest.raises(VerificationRequired):
        await verification_service.require_approved(user.id)

    await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)
    new_status = await verification_service.get_status(user.id)
    assert new_status is not None and new_status.status == "PENDING_REVIEW"


async def test_expired_pending_campus_outfit_is_rejected_and_evidence_removed(
    verification_service, auth_service, database, storage, settings
) -> None:
    user = await auth_service.get_or_create_user(1006)
    await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)
    async with database.session_factory() as session:
        async with session.begin():
            row = await VerificationRepository(session).get_pending_for_user(user.id)
            assert row is not None
            key = row.storage_key
            assert key is not None
            row.submitted_at = datetime.now(UTC) - timedelta(
                hours=settings.campus_outfit_pending_ttl_hours + 1
            )
    assert (storage._root / key).exists()

    status = await verification_service.get_status(user.id)
    assert status is not None
    assert status.status == "REJECTED"
    assert status.rejection_reason is not None
    assert "kedaluwarsa" in status.rejection_reason
    assert not (storage._root / key).exists()
    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_latest(user.id)
        assert stored is not None
        assert stored.storage_key is None


async def test_cleanup_retries_leftover_evidence(
    verification_service, auth_service, database, storage
) -> None:
    user = await auth_service.get_or_create_user(1007)
    await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)
    async with database.session_factory() as session:
        async with session.begin():
            row = await VerificationRepository(session).get_pending_for_user(user.id)
            assert row is not None
            key = row.storage_key
            assert key is not None
            row.status = "REJECTED"
            row.decided_at = datetime.now(UTC)
    assert (storage._root / key).exists()

    deleted = await verification_service.cleanup_evidence()
    assert deleted == 1
    assert not (storage._root / key).exists()
    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_latest(user.id)
        assert stored is not None and stored.storage_key is None


async def test_admin_service_campus_outfit_entry_points(
    admin_service, verification_service, auth_service, database
) -> None:
    user = await auth_service.get_or_create_user(1008)
    await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(user.id)
    assert row is not None

    with pytest.raises(AdminRequired):
        await admin_service.list_pending_campus_outfit(user.telegram_id)
    pending = await admin_service.list_pending_campus_outfit(ADMIN_TELEGRAM_ID)
    assert len(pending) == 1
    assert pending[0].telegram_id == user.telegram_id

    result = await admin_service.decide_campus_outfit(
        ADMIN_TELEGRAM_ID, row.id, approve=True
    )
    assert result.status == "APPROVED"
    stats = await admin_service.get_stats(ADMIN_TELEGRAM_ID)
    assert stats.verified_users == 1
    assert stats.pending_verifications == 0


async def test_delete_account_removes_pending_evidence_and_account(
    auth_service, verification_service, storage
) -> None:
    await auth_service.get_or_create_user(1009)
    user = await auth_service.get_user_by_telegram_id(1009)
    assert user is not None
    await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)
    assert len(list(storage._root.iterdir())) == 1

    await auth_service.delete_account(1009)
    assert await auth_service.get_user_by_telegram_id(1009) is None
    assert list(storage._root.iterdir()) == []


async def test_delete_account_fails_if_evidence_cannot_be_deleted(
    auth_service, verification_service, storage, monkeypatch
) -> None:
    await auth_service.get_or_create_user(1011)
    user = await auth_service.get_user_by_telegram_id(1011)
    assert user is not None
    await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)
    assert len(list(storage._root.iterdir())) == 1

    async def fail_delete(key: str) -> bool:
        return False

    monkeypatch.setattr(storage, "delete", fail_delete)
    with pytest.raises(VerificationStorageError):
        await auth_service.delete_account(1011)
    assert await auth_service.get_user_by_telegram_id(1011) is not None
    assert len(list(storage._root.iterdir())) == 1


async def test_delete_account_cascades_related_data(
    auth_service, make_user, likes_service, moderation_service, discovery_service, database
) -> None:
    alice = await make_user(1015, name="Alice", username="alice_user")
    bob = await make_user(1016, name="Bob")
    charlie = await make_user(1017, name="Charlie")

    await likes_service.like_user(alice.id, bob.id)
    await likes_service.like_user(bob.id, alice.id)
    await likes_service.pass_user(alice.id, charlie.id)
    await moderation_service.block_user(alice.id, charlie.id)
    await moderation_service.report_user(alice.id, bob.id, "spam", "test laporan")
    await discovery_service.update_filters(alice.id, faculties=["Fakultas A"])

    await auth_service.delete_account(alice.telegram_id)

    assert await auth_service.get_user_by_telegram_id(alice.telegram_id) is None
    assert await auth_service.get_user_by_id(bob.id) is not None
    assert await auth_service.get_user_by_id(charlie.id) is not None

    checks = [
        (Profile, Profile.user_id == alice.id),
        (CampusOutfitVerification, CampusOutfitVerification.user_id == alice.id),
        (DiscoveryFilter, DiscoveryFilter.user_id == alice.id),
        (Like, or_(Like.sender_id == alice.id, Like.receiver_id == alice.id)),
        (Pass, or_(Pass.sender_id == alice.id, Pass.receiver_id == alice.id)),
        (Match, or_(Match.user_one_id == alice.id, Match.user_two_id == alice.id)),
        (Block, or_(Block.blocker_id == alice.id, Block.blocked_id == alice.id)),
        (Report, or_(Report.reporter_id == alice.id, Report.reported_user_id == alice.id)),
    ]
    async with database.session_factory() as session:
        for model, condition in checks:
            count = (
                await session.execute(select(func.count(model.id)).where(condition))
            ).scalar_one()
            assert count == 0, f"{model.__name__} rows remained after account deletion"


async def test_deleted_user_is_created_fresh_without_verification(
    auth_service, make_user, database
) -> None:
    old_user = await make_user(1024, create_profile=False)
    old_id = old_user.id
    await auth_service.delete_account(1024)
    assert await auth_service.get_user_by_telegram_id(1024) is None

    new_user = await auth_service.get_or_create_user(1024)
    assert new_user.id != old_id
    assert new_user.email is None
    assert new_user.email_verified is False
    async with database.session_factory() as session:
        assert await VerificationRepository(session).is_approved(new_user.id) is False


async def test_delete_missing_account_raises(auth_service) -> None:
    with pytest.raises(UserNotFound):
        await auth_service.delete_account(987654)


async def test_suspended_user_cannot_submit_campus_outfit(
    auth_service, verification_service, database
) -> None:
    await auth_service.get_or_create_user(1025)
    user = await auth_service.get_user_by_telegram_id(1025)
    assert user is not None
    async with database.session_factory() as session:
        async with session.begin():
            stored = await session.get(User, user.id)
            assert stored is not None
            stored.account_status = "suspended"
    with pytest.raises(AccountInactive):
        await verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True)



async def test_evidence_is_deleted_only_after_decision_commit(
    verification_service, auth_service, database, storage, monkeypatch
) -> None:
    user = await auth_service.get_or_create_user(1030)
    await verification_service.submit_campus_outfit(
        user.id, VALID_PHOTO_BYTES, consent=True
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(user.id)
    assert row is not None

    observed_statuses: list[str] = []
    original_delete = storage.delete

    async def observing_delete(key: str) -> bool:
        async with database.session_factory() as session:
            current = await VerificationRepository(session).get_by_id(row.id)
            assert current is not None
            observed_statuses.append(current.status)
        return await original_delete(key)

    monkeypatch.setattr(storage, "delete", observing_delete)
    result = await verification_service.decide(row.id, ADMIN_TELEGRAM_ID, approve=True)
    assert result.evidence_deleted is True
    assert observed_statuses == ["APPROVED"]

    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_by_id(row.id)
        assert stored is not None
        assert stored.status == "APPROVED"
        assert stored.storage_key is None


async def test_decision_keeps_storage_key_when_delete_fails_then_retries(
    verification_service, auth_service, database, storage, monkeypatch
) -> None:
    user = await auth_service.get_or_create_user(1031)
    await verification_service.submit_campus_outfit(
        user.id, VALID_PHOTO_BYTES, consent=True
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(user.id)
    assert row is not None and row.storage_key is not None
    key = row.storage_key

    async def fail_delete(_key: str) -> bool:
        return False

    monkeypatch.setattr(storage, "delete", fail_delete)
    result = await verification_service.decide(row.id, ADMIN_TELEGRAM_ID, approve=True)
    assert result.status == "APPROVED"
    assert result.evidence_deleted is False
    assert (storage._root / key).exists()
    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_by_id(row.id)
        assert stored is not None
        assert stored.status == "APPROVED"
        assert stored.storage_key == key

    monkeypatch.undo()
    assert await verification_service.cleanup_evidence() == 1
    assert not (storage._root / key).exists()
    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_by_id(row.id)
        assert stored is not None
        assert stored.storage_key is None


async def test_expiry_commits_status_and_keeps_key_on_cleanup_failure(
    verification_service, auth_service, database, storage, settings, monkeypatch
) -> None:
    user = await auth_service.get_or_create_user(1032)
    await verification_service.submit_campus_outfit(
        user.id, VALID_PHOTO_BYTES, consent=True
    )
    async with database.session_factory() as session:
        async with session.begin():
            row = await VerificationRepository(session).get_pending_for_user(user.id)
            assert row is not None
            key = row.storage_key
            assert key is not None
            row.submitted_at = datetime.now(UTC) - timedelta(
                hours=settings.campus_outfit_pending_ttl_hours + 1
            )

    async def fail_delete(_key: str) -> bool:
        return False

    monkeypatch.setattr(storage, "delete", fail_delete)
    assert await verification_service.expire_stale_pending(user_id=user.id) == 1
    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_by_id(row.id)
        assert stored is not None
        assert stored.status == "REJECTED"
        assert stored.storage_key == key
    assert (storage._root / key).exists()

    monkeypatch.undo()
    status = await verification_service.get_status(user.id)
    assert status is not None and status.status == "REJECTED"
    assert not (storage._root / key).exists()
    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_by_id(row.id)
        assert stored is not None
        assert stored.storage_key is None


async def test_concurrent_decisions_only_one_succeeds(
    verification_service, auth_service, database
) -> None:
    import asyncio

    user = await auth_service.get_or_create_user(1033)
    await verification_service.submit_campus_outfit(
        user.id, VALID_PHOTO_BYTES, consent=True
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(user.id)
    assert row is not None

    results = await asyncio.gather(
        verification_service.decide(row.id, ADMIN_TELEGRAM_ID, approve=True),
        verification_service.decide(row.id, ADMIN_TELEGRAM_ID, approve=False, reason="x"),
        return_exceptions=True,
    )
    successes = [item for item in results if not isinstance(item, Exception)]
    failures = [item for item in results if isinstance(item, Exception)]
    assert len(successes) == 1
    assert len(failures) == 1
    assert isinstance(failures[0], VerificationAlreadyDecided)

    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_by_id(row.id)
        assert stored is not None
        assert stored.status == successes[0].status
        assert stored.reviewed_by_admin_telegram_id == ADMIN_TELEGRAM_ID
        assert stored.storage_key is None


async def test_concurrent_duplicate_submissions_create_one_pending(
    verification_service, auth_service, database, storage
) -> None:
    import asyncio

    user = await auth_service.get_or_create_user(1034)
    results = await asyncio.gather(
        verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True),
        verification_service.submit_campus_outfit(user.id, VALID_PHOTO_BYTES, consent=True),
        return_exceptions=True,
    )
    successes = [item for item in results if not isinstance(item, Exception)]
    failures = [item for item in results if isinstance(item, Exception)]
    assert len(successes) == 1
    assert len(failures) == 1
    assert isinstance(failures[0], VerificationPending)
    assert len(list(storage._root.iterdir())) == 1
    async with database.session_factory() as session:
        pending = await VerificationRepository(session).get_pending_for_user(user.id)
        assert pending is not None


async def test_legacy_email_verified_does_not_approve_campus_outfit(
    auth_service, database
) -> None:
    from sqlalchemy import text

    user = await auth_service.get_or_create_user(1035)
    async with database.session_factory() as session:
        async with session.begin():
            stored = await session.get(User, user.id)
            assert stored is not None
            stored.email = "legacy@example.test"
            stored.email_verified = True
    async with database.session_factory() as session:
        assert await VerificationRepository(session).is_approved(user.id) is False
        ktm_table = (
            await session.execute(text("SELECT to_regclass('public.ktm_verifications')"))
        ).scalar_one()
        campus_table = (
            await session.execute(
                text("SELECT to_regclass('public.campus_outfit_verifications')")
            )
        ).scalar_one()
    assert ktm_table is None
    assert campus_table is not None


async def test_delete_account_fails_when_storage_unavailable_with_evidence(
    verification_service, database
) -> None:
    from app.modules.authentication.service import AuthenticationService

    auth_without_storage = AuthenticationService(database.session_factory, None)
    user = await auth_without_storage.get_or_create_user(1040)
    await verification_service.submit_campus_outfit(
        user.id, VALID_PHOTO_BYTES, consent=True
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(user.id)
    assert row is not None and row.storage_key is not None
    key = row.storage_key

    with pytest.raises(VerificationStorageError):
        await auth_without_storage.delete_account(1040)

    assert await auth_without_storage.get_user_by_telegram_id(1040) is not None
    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_by_id(row.id)
        assert stored is not None
        assert stored.storage_key == key


async def test_delete_account_without_evidence_and_no_storage_succeeds(
    auth_service, database
) -> None:
    from app.modules.authentication.service import AuthenticationService

    auth_without_storage = AuthenticationService(database.session_factory, None)
    await auth_without_storage.get_or_create_user(1041)
    await auth_without_storage.delete_account(1041)
    assert await auth_without_storage.get_user_by_telegram_id(1041) is None


async def test_delete_account_storage_exception_preserves_account_and_reference(
    auth_service, verification_service, database, storage, monkeypatch
) -> None:
    await auth_service.get_or_create_user(1042)
    user = await auth_service.get_user_by_telegram_id(1042)
    assert user is not None
    await verification_service.submit_campus_outfit(
        user.id, VALID_PHOTO_BYTES, consent=True
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(user.id)
    assert row is not None and row.storage_key is not None
    key = row.storage_key

    async def raise_delete(_key: str) -> bool:
        raise RuntimeError("storage unavailable")

    monkeypatch.setattr(storage, "delete", raise_delete)
    with pytest.raises(VerificationStorageError):
        await auth_service.delete_account(1042)
    assert await auth_service.get_user_by_telegram_id(1042) is not None
    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_by_id(row.id)
        assert stored is not None
        assert stored.storage_key == key
    assert (storage._root / key).exists()


async def test_delete_account_database_failure_keeps_account_for_retry(
    auth_service, verification_service, database, storage, monkeypatch
) -> None:
    from app.modules.authentication.repository import AuthenticationRepository

    await auth_service.get_or_create_user(1043)
    user = await auth_service.get_user_by_telegram_id(1043)
    assert user is not None
    await verification_service.submit_campus_outfit(
        user.id, VALID_PHOTO_BYTES, consent=True
    )
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_pending_for_user(user.id)
    assert row is not None and row.storage_key is not None
    key = row.storage_key

    async def fail_delete_user(self, user_id: int) -> None:
        raise RuntimeError("database commit failure")

    monkeypatch.setattr(AuthenticationRepository, "delete_user", fail_delete_user)
    with pytest.raises(RuntimeError):
        await auth_service.delete_account(1043)
    assert await auth_service.get_user_by_telegram_id(1043) is not None
    async with database.session_factory() as session:
        stored = await VerificationRepository(session).get_by_id(row.id)
        assert stored is not None
        assert stored.storage_key == key

    monkeypatch.undo()
    await auth_service.delete_account(1043)
    assert await auth_service.get_user_by_telegram_id(1043) is None
    assert not (storage._root / key).exists()
