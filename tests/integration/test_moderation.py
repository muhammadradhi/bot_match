from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import func, select, text

from app.core.exceptions import (
    AccountInactive,
    AdminConflict,
    AdminRequired,
    AlreadyReported,
    RateLimitExceeded,
    SelfInteraction,
    ValidationError,
    VerificationRequired,
)
from app.database.models import Block, Like, Match, Report, User
from app.modules.moderation.service import ModerationService
from tests.conftest import ADMIN_TELEGRAM_ID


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


async def test_admin_cannot_moderate_reports_involving_self(
    make_user, moderation_service, admin_service, auth_service, database
) -> None:
    admin_user = await make_user(ADMIN_TELEGRAM_ID, name="Admin")
    bob = await make_user(5201, name="Bob")

    report_by_admin = await moderation_service.report_user(
        admin_user.id, bob.id, "spam"
    )
    with pytest.raises(AdminConflict):
        await admin_service.review_report(
            ADMIN_TELEGRAM_ID, report_by_admin, "suspend"
        )
    bob_after = await auth_service.get_user_by_id(bob.id)
    assert bob_after is not None and bob_after.account_status == "active"

    report_about_admin = await moderation_service.report_user(
        bob.id, admin_user.id, "harassment"
    )
    with pytest.raises(AdminConflict):
        await admin_service.review_report(ADMIN_TELEGRAM_ID, report_about_admin, "ban")
    admin_after = await auth_service.get_user_by_id(admin_user.id)
    assert admin_after is not None and admin_after.account_status == "active"

    async with database.session_factory() as session:
        for report_id in (report_by_admin, report_about_admin):
            report = await session.get(Report, report_id)
            assert report is not None
            assert report.status == "open"
            assert report.reviewed_at is None

    with pytest.raises(AdminConflict):
        await admin_service.restore_user(ADMIN_TELEGRAM_ID, ADMIN_TELEGRAM_ID)


async def test_concurrent_report_review_applies_once(
    make_user, moderation_service, admin_service, auth_service, database
) -> None:
    alice = await make_user(5210)
    bob = await make_user(5211)
    report_id = await moderation_service.report_user(alice.id, bob.id, "spam")

    async def review(action: str) -> str:
        await admin_service.review_report(ADMIN_TELEGRAM_ID, report_id, action)
        return action

    results = await asyncio.gather(
        review("suspend"),
        review("ban"),
        return_exceptions=True,
    )
    successes = [item for item in results if isinstance(item, str)]
    failures = [item for item in results if isinstance(item, Exception)]
    assert len(successes) == 1
    assert len(failures) == 1
    assert isinstance(failures[0], ValidationError)

    expected_status = "suspended" if successes[0] == "suspend" else "banned"
    bob_after = await auth_service.get_user_by_id(bob.id)
    assert bob_after is not None
    assert bob_after.account_status == expected_status
    async with database.session_factory() as session:
        report = await session.get(Report, report_id)
        assert report is not None
        assert report.status == "actioned"
        assert report.reviewed_at is not None

    with pytest.raises(ValidationError):
        await admin_service.review_report(ADMIN_TELEGRAM_ID, report_id, "dismiss")
    bob_again = await auth_service.get_user_by_id(bob.id)
    assert bob_again is not None
    assert bob_again.account_status == expected_status


async def test_concurrent_duplicate_reports_create_one_open_report(
    make_user, moderation_service, database
) -> None:
    alice = await make_user(5220)
    bob = await make_user(5221)
    results = await asyncio.gather(
        moderation_service.report_user(alice.id, bob.id, "spam"),
        moderation_service.report_user(alice.id, bob.id, "harassment"),
        return_exceptions=True,
    )
    successes = [item for item in results if isinstance(item, int)]
    failures = [item for item in results if isinstance(item, Exception)]
    assert len(successes) == 1
    assert len(failures) == 1
    assert isinstance(failures[0], AlreadyReported)

    async with database.session_factory() as session:
        count = (
            await session.execute(
                select(func.count(Report.id)).where(
                    Report.reporter_id == alice.id,
                    Report.reported_user_id == bob.id,
                    Report.status == "open",
                )
            )
        ).scalar_one()
        assert count == 1


async def test_concurrent_reports_respect_rate_limit(
    make_user, moderation_service, database, settings
) -> None:
    limited_service = ModerationService(
        database.session_factory,
        settings.model_copy(update={"report_max_per_hour": 2}),
    )
    reporter = await make_user(5230)
    targets = [await make_user(5231 + index) for index in range(5)]

    results = await asyncio.gather(
        *(
            limited_service.report_user(reporter.id, target.id, "spam", f"report {index}")
            for index, target in enumerate(targets)
        ),
        return_exceptions=True,
    )
    successes = [item for item in results if isinstance(item, int)]
    failures = [item for item in results if isinstance(item, Exception)]
    assert len(successes) == 2
    assert len(failures) == 3
    assert all(isinstance(item, RateLimitExceeded) for item in failures)

    async with database.session_factory() as session:
        count = (
            await session.execute(
                select(func.count(Report.id)).where(Report.reporter_id == reporter.id)
            )
        ).scalar_one()
        assert count == 2


async def test_open_report_partial_unique_index_exists(database) -> None:
    async with database.session_factory() as session:
        rows = (
            await session.execute(
                text(
                    "SELECT indexname, indexdef FROM pg_indexes "
                    "WHERE tablename = 'reports' "
                    "AND indexname = 'uq_reports_open_reporter_reported'"
                )
            )
        ).all()
    assert len(rows) == 1
    index_name, definition = rows[0]
    assert index_name == "uq_reports_open_reporter_reported"
    assert "UNIQUE" in definition
    assert "WHERE" in definition and "open" in definition


async def test_block_list_pagination_safe_profiles_and_verification_gate(
    make_user, moderation_service, database
) -> None:
    viewer = await make_user(5300, name="Viewer")
    blocked_users = [
        await make_user(5301 + index, name=f"Blokir {index}", username=f"user_{index}")
        for index in range(7)
    ]
    for target in blocked_users:
        assert await moderation_service.block_user(viewer.id, target.id) is True

    page_zero, total = await moderation_service.list_blocked_users(
        viewer.id, limit=3, offset=0
    )
    page_one, _ = await moderation_service.list_blocked_users(
        viewer.id, limit=3, offset=3
    )
    page_two, _ = await moderation_service.list_blocked_users(
        viewer.id, limit=3, offset=6
    )
    assert total == 7
    assert len(page_zero) == 3
    assert len(page_one) == 3
    assert len(page_two) == 1
    listed_ids = {
        item.user_id for page in (page_zero, page_one, page_two) for item in page
    }
    assert listed_ids == {target.id for target in blocked_users}
    for item in [*page_zero, *page_one, *page_two]:
        assert item.profile.name.startswith("Blokir ")
        assert not hasattr(item, "telegram_id")
        assert not hasattr(item.profile, "telegram_id")
        assert not hasattr(item.profile, "username")

    reverse_user = await make_user(5310, name="Reverse")
    await moderation_service.block_user(reverse_user.id, viewer.id)
    viewer_list, _ = await moderation_service.list_blocked_users(
        viewer.id, limit=20, offset=0
    )
    assert reverse_user.id not in {item.user_id for item in viewer_list}

    unverified = await make_user(5311, verify=False, create_profile=False)
    with pytest.raises(VerificationRequired):
        await moderation_service.block_user(unverified.id, viewer.id)
    with pytest.raises(VerificationRequired):
        await moderation_service.list_blocked_users(unverified.id, limit=5, offset=0)
    with pytest.raises(VerificationRequired):
        await moderation_service.get_blocked_user(unverified.id, viewer.id)
    with pytest.raises(VerificationRequired):
        await moderation_service.unblock_user(unverified.id, viewer.id)

    async with database.session_factory() as session:
        async with session.begin():
            inactive = await session.get(User, viewer.id)
            assert inactive is not None
            inactive.account_status = "suspended"
    with pytest.raises(AccountInactive):
        await moderation_service.list_blocked_users(viewer.id, limit=5, offset=0)


async def test_unblock_authorization_and_reverse_block_isolation(
    make_user, moderation_service
) -> None:
    alice = await make_user(5320, name="Alice")
    bob = await make_user(5321, name="Bob")
    carol = await make_user(5322, name="Carol")

    await moderation_service.block_user(alice.id, bob.id)
    await moderation_service.block_user(carol.id, alice.id)

    assert await moderation_service.unblock_user(bob.id, alice.id) is False
    assert await moderation_service.get_blocked_user(alice.id, bob.id) is not None
    assert await moderation_service.unblock_user(alice.id, carol.id) is False
    carol_list, _ = await moderation_service.list_blocked_users(
        carol.id, limit=10, offset=0
    )
    assert {item.user_id for item in carol_list} == {alice.id}

    with pytest.raises(SelfInteraction):
        await moderation_service.unblock_user(alice.id, alice.id)
    assert await moderation_service.get_blocked_user(alice.id, alice.id) is None

    assert await moderation_service.unblock_user(alice.id, bob.id) is True
    assert await moderation_service.unblock_user(alice.id, bob.id) is False
    assert await moderation_service.get_blocked_user(alice.id, bob.id) is None
    carol_list_after, _ = await moderation_service.list_blocked_users(
        carol.id, limit=10, offset=0
    )
    assert {item.user_id for item in carol_list_after} == {alice.id}


async def test_unblock_does_not_restore_match_contact_or_notes(
    make_user, likes_service, matching_service, moderation_service, database
) -> None:
    alice = await make_user(5330, name="Alice", username="alice_u")
    bob = await make_user(5331, name="Bob", username="bob_u")
    await likes_service.like_user(alice.id, bob.id, note="Untuk Bob")
    result = await likes_service.like_user(bob.id, alice.id, note="Untuk Alice")
    assert result.match_created and result.match_id is not None
    match_id = result.match_id

    assert await moderation_service.block_user(alice.id, bob.id) is True
    assert await matching_service.list_matches(alice.id) == []
    assert await matching_service.list_matches(bob.id) == []

    assert await moderation_service.unblock_user(alice.id, bob.id) is True

    alice_view = await matching_service.get_match_detail(alice.id, match_id)
    bob_view = await matching_service.get_match_detail(bob.id, match_id)
    assert alice_view.status == "unmatched"
    assert bob_view.status == "unmatched"
    assert alice_view.chat_url is None and bob_view.chat_url is None
    assert alice_view.incoming_note is None and bob_view.incoming_note is None
    assert await matching_service.list_matches(alice.id) == []
    assert await matching_service.list_matches(bob.id) == []
    assert await matching_service.get_notification_data(match_id) is None

    async with database.session_factory() as session:
        likes = (await session.execute(select(Like))).scalars().all()
        blocks = (await session.execute(select(Block))).scalars().all()
    assert len(likes) == 2
    assert blocks == []


async def test_unblock_allows_rediscovery_per_discovery_rules(
    make_user, discovery_service, moderation_service
) -> None:
    viewer = await make_user(5340, name="Viewer")
    target = await make_user(5341, name="Target")

    assert await moderation_service.block_user(viewer.id, target.id) is True
    assert await discovery_service.get_next_candidate(viewer.id) is None

    assert await moderation_service.unblock_user(viewer.id, target.id) is True
    candidate = await discovery_service.get_next_candidate(viewer.id)
    assert candidate is not None
    assert candidate.user_id == target.id
