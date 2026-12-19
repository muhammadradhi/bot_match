from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.exceptions import (
    AdminConflict,
    AdminRequired,
    UserNotFound,
    ValidationError,
)
from app.database.models import AdminAuditLog, CampusOutfitVerification
from app.integrations.storage.file import PrivateFileStorage
from app.modules.verification.repository import VerificationRepository
from tests.conftest import ADMIN_TELEGRAM_ID, VALID_PHOTO_BYTES

pytestmark = pytest.mark.asyncio


async def test_admin_search_user_detail_and_extended_stats(
    make_user, moderation_service, admin_service
) -> None:
    alice = await make_user(6001, name="Alice Searchable")
    bob = await make_user(6002, name="Bob Target")
    report_id = await moderation_service.report_user(
        alice.id, bob.id, "harassment", "Pesan kasar"
    )

    with pytest.raises(AdminRequired):
        await admin_service.search_users(alice.telegram_id, "Alice")
    with pytest.raises(AdminRequired):
        await admin_service.get_user_detail(alice.telegram_id, bob.telegram_id)

    stats = await admin_service.get_stats(ADMIN_TELEGRAM_ID)
    assert stats.total_users == 2
    assert stats.active_users == 2
    assert stats.verified_users == 2
    assert stats.approved_verifications == 2
    assert stats.pending_verifications == 0
    assert stats.rejected_verifications == 0
    assert stats.suspended_users == 0
    assert stats.banned_users == 0

    by_name = await admin_service.search_users(ADMIN_TELEGRAM_ID, "Searchable")
    assert [user.telegram_id for user in by_name] == [alice.telegram_id]
    assert by_name[0].verification_status == "APPROVED"

    by_id = await admin_service.search_users(ADMIN_TELEGRAM_ID, str(bob.telegram_id))
    assert [user.telegram_id for user in by_id] == [bob.telegram_id]

    escaped = await admin_service.search_users(ADMIN_TELEGRAM_ID, "%")
    assert escaped == []
    with pytest.raises(ValidationError):
        await admin_service.search_users(ADMIN_TELEGRAM_ID, "   ")

    detail = await admin_service.get_user_detail(
        ADMIN_TELEGRAM_ID, bob.telegram_id
    )
    assert detail.profile is not None
    assert detail.profile.name == "Bob Target"
    assert detail.account_status == "active"
    assert detail.discovery_enabled is True
    assert len(detail.moderation_history) == 1
    assert detail.moderation_history[0].report_id == report_id
    assert detail.moderation_history[0].role == "reported"
    assert detail.moderation_history[0].category == "harassment"

    with pytest.raises(UserNotFound):
        await admin_service.get_user_detail(ADMIN_TELEGRAM_ID, 99999999)


async def test_admin_user_moderation_transitions_and_audit(
    make_user, admin_service, auth_service, database
) -> None:
    bob = await make_user(6010, name="Bob Moderate")

    with pytest.raises(AdminRequired):
        await admin_service.suspend_user(bob.telegram_id, bob.telegram_id)
    with pytest.raises(AdminConflict):
        await admin_service.suspend_user(ADMIN_TELEGRAM_ID, ADMIN_TELEGRAM_ID)
    with pytest.raises(AdminConflict):
        await admin_service.restore_user(ADMIN_TELEGRAM_ID, ADMIN_TELEGRAM_ID)

    suspended = await admin_service.suspend_user(ADMIN_TELEGRAM_ID, bob.telegram_id)
    assert suspended.previous_status == "active"
    assert suspended.account_status == "suspended"
    with pytest.raises(ValidationError):
        await admin_service.suspend_user(ADMIN_TELEGRAM_ID, bob.telegram_id)

    banned = await admin_service.ban_user(ADMIN_TELEGRAM_ID, bob.telegram_id)
    assert banned.previous_status == "suspended"
    assert banned.account_status == "banned"
    with pytest.raises(ValidationError):
        await admin_service.ban_user(ADMIN_TELEGRAM_ID, bob.telegram_id)
    with pytest.raises(ValidationError):
        await admin_service.suspend_user(ADMIN_TELEGRAM_ID, bob.telegram_id)

    restored = await admin_service.restore_user(ADMIN_TELEGRAM_ID, bob.telegram_id)
    assert restored.previous_status == "banned"
    assert restored.account_status == "active"
    with pytest.raises(ValidationError):
        await admin_service.restore_user(ADMIN_TELEGRAM_ID, bob.telegram_id)

    refreshed = await auth_service.get_user_by_id(bob.id)
    assert refreshed is not None and refreshed.account_status == "active"
    activity = await admin_service.list_recent_activity(ADMIN_TELEGRAM_ID)
    assert [entry.action for entry in activity] == [
        "user.restore",
        "user.ban",
        "user.suspend",
    ]
    assert activity[0].admin_telegram_id == ADMIN_TELEGRAM_ID
    assert activity[0].target_type == "user"
    assert activity[0].target_id == bob.telegram_id
    assert await admin_service.count_recent_activity(ADMIN_TELEGRAM_ID) == 3

    async with database.session_factory() as session:
        rows = (await session.execute(select(AdminAuditLog))).scalars().all()
        assert len(rows) == 3


async def test_admin_report_review_returns_result_and_audits(
    make_user, moderation_service, admin_service, auth_service, database
) -> None:
    alice = await make_user(6020, name="Alice Reporter")
    bob = await make_user(6021, name="Bob Reported")
    report_id = await moderation_service.report_user(alice.id, bob.id, "spam")

    result = await admin_service.review_report(
        ADMIN_TELEGRAM_ID, report_id, "suspend"
    )
    assert result.report_id == report_id
    assert result.action == "suspend"
    assert result.report_status == "actioned"
    assert result.reported_user_id == bob.id
    assert result.target_telegram_id == bob.telegram_id
    assert result.account_status == "suspended"

    updated = await auth_service.get_user_by_id(bob.id)
    assert updated is not None and updated.account_status == "suspended"
    activity = await admin_service.list_recent_activity(ADMIN_TELEGRAM_ID)
    assert activity[0].action == "report.suspend"
    assert activity[0].target_type == "report"
    assert activity[0].target_id == report_id
    assert activity[0].details["reported_user_id"] == bob.id
    assert activity[0].details["account_status"] == "suspended"

    with pytest.raises(ValidationError):
        await admin_service.review_report(ADMIN_TELEGRAM_ID, report_id, "dismiss")
    async with database.session_factory() as session:
        assert len((await session.execute(select(AdminAuditLog))).scalars().all()) == 1


async def test_admin_campus_outfit_review_facade_and_audit(
    make_user,
    admin_service,
    auth_service,
    database,
    storage: PrivateFileStorage,
) -> None:
    pending = await make_user(
        6030,
        name="Pending Student",
        verify=False,
        pending_verification=True,
        create_profile=False,
    )
    with pytest.raises(AdminRequired):
        await admin_service.list_pending_campus_outfit(pending.telegram_id)

    items = await admin_service.list_pending_campus_outfit(ADMIN_TELEGRAM_ID)
    assert len(items) == 1
    item = items[0]
    assert item.telegram_id == pending.telegram_id
    assert await admin_service.count_pending_campus_outfit(ADMIN_TELEGRAM_ID) == 1

    detail = await admin_service.get_campus_outfit_detail(
        ADMIN_TELEGRAM_ID, item.verification_id
    )
    assert detail.status == "PENDING_REVIEW"
    assert detail.has_evidence is True
    assert (
        await admin_service.load_campus_outfit_evidence(
            ADMIN_TELEGRAM_ID, item.verification_id
        )
        == VALID_PHOTO_BYTES
    )

    result = await admin_service.decide_campus_outfit(
        ADMIN_TELEGRAM_ID, item.verification_id, approve=True
    )
    assert result.status == "APPROVED"
    assert result.telegram_id == pending.telegram_id
    assert result.evidence_deleted is True
    assert await admin_service.count_pending_campus_outfit(ADMIN_TELEGRAM_ID) == 0
    assert await auth_service.get_user_by_telegram_id(pending.telegram_id) is not None
    async with database.session_factory() as session:
        row = await VerificationRepository(session).get_by_id(item.verification_id)
        assert row is not None
        assert row.storage_key is None
        assert row.reviewed_by_admin_telegram_id == ADMIN_TELEGRAM_ID

    activity = await admin_service.list_recent_activity(ADMIN_TELEGRAM_ID)
    assert activity[0].action == "campus_outfit.approve"
    assert activity[0].target_type == "campus_outfit_verification"
    assert activity[0].target_id == item.verification_id
    assert activity[0].details["user_id"] == pending.id
    assert activity[0].details["evidence_deleted"] is True

    rejected_user = await make_user(
        6031,
        name="Rejected Student",
        verify=False,
        pending_verification=True,
        create_profile=False,
    )
    rejected_items = await admin_service.list_pending_campus_outfit(ADMIN_TELEGRAM_ID)
    rejected_item = next(
        entry
        for entry in rejected_items
        if entry.telegram_id == rejected_user.telegram_id
    )
    rejected = await admin_service.decide_campus_outfit(
        ADMIN_TELEGRAM_ID,
        rejected_item.verification_id,
        approve=False,
        reason="  Seragam tidak sesuai  ",
    )
    assert rejected.status == "REJECTED"
    assert rejected.rejection_reason == "Seragam tidak sesuai"
    activity = await admin_service.list_recent_activity(ADMIN_TELEGRAM_ID)
    assert activity[0].action == "campus_outfit.reject"
    assert activity[0].target_id == rejected_item.verification_id
    async with database.session_factory() as session:
        rejected_row = await session.get(
            CampusOutfitVerification, rejected_item.verification_id
        )
        assert rejected_row is not None and rejected_row.storage_key is None
    assert list(storage._root.iterdir()) == []
