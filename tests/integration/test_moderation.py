from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.exceptions import (
    AccountInactive,
    AdminRequired,
    AlreadyReported,
    SelfInteraction,
    ValidationError,
)
from app.database.models import Match, Report, User


async def test_block_unmatches_and_prevents_future_matching(
    make_user, likes_service, moderation_service, matching_service
) -> None:
    alice = await make_user(5001)
    bob = await make_user(5002)
    await likes_service.like_user(alice.id, bob.id)
    result = await likes_service.like_user(bob.id, alice.id)
    assert result.match_created

    assert await moderation_service.block_user(alice.id, bob.id) is True
    assert await moderation_service.block_user(alice.id, bob.id) is False
    assert await matching_service.list_matches(alice.id) == []
    assert await matching_service.list_matches(bob.id) == []

    with pytest.raises(SelfInteraction):
        await moderation_service.block_user(alice.id, alice.id)


async def test_report_creation_and_duplicate_open_report(
    make_user, moderation_service, database
) -> None:
    alice = await make_user(5010)
    bob = await make_user(5011)
    report_id = await moderation_service.report_user(
        alice.id, bob.id, "harassment", "Pesan tidak sopan"
    )
    async with database.session_factory() as session:
        report = await session.get(Report, report_id)
        assert report is not None
        assert report.status == "open"
        assert report.category == "harassment"
        assert report.description == "Pesan tidak sopan"

    with pytest.raises(AlreadyReported):
        await moderation_service.report_user(alice.id, bob.id, "spam")


async def test_report_validation(make_user, moderation_service) -> None:
    alice = await make_user(5020)
    bob = await make_user(5021)
    with pytest.raises(SelfInteraction):
        await moderation_service.report_user(alice.id, alice.id, "spam")
    with pytest.raises(ValidationError):
        await moderation_service.report_user(alice.id, bob.id, "unknown")
    with pytest.raises(ValidationError):
        await moderation_service.report_user(alice.id, bob.id, "spam", "x" * 501)


async def test_admin_statistics_and_authorization(
    make_user, likes_service, moderation_service, admin_service
) -> None:
    alice = await make_user(5030)
    bob = await make_user(5031)
    await likes_service.like_user(alice.id, bob.id)
    await likes_service.like_user(bob.id, alice.id)
    await moderation_service.report_user(alice.id, bob.id, "spam")

    with pytest.raises(AdminRequired):
        await admin_service.get_stats(alice.telegram_id)
    with pytest.raises(AdminRequired):
        await admin_service.list_open_reports(alice.telegram_id)

    stats = await admin_service.get_stats(999999)
    assert stats.total_users == 2
    assert stats.verified_users == 2
    assert stats.profiles == 2
    assert stats.active_matches == 1
    assert stats.open_reports == 1

    reports = await admin_service.list_open_reports(999999)
    assert len(reports) == 1
    assert reports[0].reported_telegram_id == bob.telegram_id


async def test_admin_review_report_suspend_ban_restore(
    make_user, moderation_service, admin_service, auth_service, database
) -> None:
    alice = await make_user(5040, name="Alice")
    bob = await make_user(5041, name="Bob")
    carol = await make_user(5042, name="Carol")

    report_suspend = await moderation_service.report_user(alice.id, bob.id, "spam")
    report_ban = await moderation_service.report_user(alice.id, carol.id, "fake_profile")

    with pytest.raises(AdminRequired):
        await admin_service.review_report(alice.telegram_id, report_suspend, "suspend")

    await admin_service.review_report(999999, report_suspend, "suspend")
    await admin_service.review_report(999999, report_ban, "ban")

    bob_after = await auth_service.get_user_by_id(bob.id)
    carol_after = await auth_service.get_user_by_id(carol.id)
    assert bob_after is not None and bob_after.account_status == "suspended"
    assert carol_after is not None and carol_after.account_status == "banned"

    async with database.session_factory() as session:
        stored = await session.get(Report, report_suspend)
        assert stored is not None and stored.status == "actioned"
        assert stored.reviewed_at is not None

    with pytest.raises(ValidationError):
        await admin_service.review_report(999999, report_suspend, "dismiss")

    # Suspended user cannot perform sensitive operations.
    with pytest.raises(AccountInactive):
        await moderation_service.report_user(bob.id, carol.id, "spam")

    await admin_service.restore_user(999999, bob.telegram_id)
    bob_restored = await auth_service.get_user_by_id(bob.id)
    assert bob_restored is not None and bob_restored.account_status == "active"


async def test_admin_dismiss_report(make_user, moderation_service, admin_service, database) -> None:
    alice = await make_user(5050)
    bob = await make_user(5051)
    report_id = await moderation_service.report_user(alice.id, bob.id, "other", "catatan")
    await admin_service.review_report(999999, report_id, "dismiss")
    async with database.session_factory() as session:
        report = await session.get(Report, report_id)
        assert report is not None
        assert report.status == "dismissed"
        users = (await session.execute(select(User).where(User.id == bob.id))).scalar_one()
        assert users.account_status == "active"
        matches = (await session.execute(select(Match))).scalars().all()
        assert matches == []
