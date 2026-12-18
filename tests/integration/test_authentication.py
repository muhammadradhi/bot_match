from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, or_, select

from app.core.exceptions import (
    EmailAlreadyRegistered,
    EmailDeliveryError,
    EmailDomainNotAllowed,
    InvalidOtp,
    OtpRequestTooSoon,
    RateLimitExceeded,
    ValidationError,
)
from app.database.models import (
    Block,
    EmailVerification,
    Like,
    Match,
    Pass,
    Profile,
    Report,
)
from tests.conftest import ALLOWED_DOMAIN


async def test_get_or_create_user_is_idempotent(auth_service) -> None:
    first = await auth_service.get_or_create_user(1001)
    second = await auth_service.get_or_create_user(1001)
    assert first.id == second.id
    assert first.email_verified is False
    assert first.account_status == "active"


async def test_request_otp_stores_hash_and_sends_email(
    auth_service, email_sender, database
) -> None:
    user = await auth_service.get_or_create_user(1002)
    await auth_service.request_email_verification(1002, f"User1002@{ALLOWED_DOMAIN}")

    assert len(email_sender.sent) == 1
    sent = email_sender.sent[0]
    assert sent["to_email"] == f"user1002@{ALLOWED_DOMAIN}"
    assert len(sent["otp"]) == 6

    async with database.session_factory() as session:
        row = (
            await session.execute(
                select(EmailVerification).where(EmailVerification.user_id == user.id)
            )
        ).scalar_one()
    assert row.otp_hash != sent["otp"]
    assert row.email == f"user1002@{ALLOWED_DOMAIN}"
    assert row.consumed_at is None
    assert row.expires_at > datetime.now(UTC)


async def test_request_otp_rejects_non_allowed_domain(auth_service, email_sender) -> None:
    await auth_service.get_or_create_user(1003)
    with pytest.raises(EmailDomainNotAllowed):
        await auth_service.request_email_verification(1003, "user@gmail.com")
    assert email_sender.sent == []


async def test_request_otp_rejects_invalid_email(auth_service) -> None:
    await auth_service.get_or_create_user(1004)
    with pytest.raises(ValidationError):
        await auth_service.request_email_verification(1004, "not-an-email")


async def test_duplicate_email_is_rejected(make_user, auth_service, email_sender) -> None:
    await make_user(1005, create_profile=False)
    await auth_service.get_or_create_user(1006)
    with pytest.raises(EmailAlreadyRegistered):
        await auth_service.request_email_verification(1006, f"user1005@{ALLOWED_DOMAIN}")
    assert len(email_sender.sent) == 1


async def test_resend_cooldown_enforced(auth_service, email_sender) -> None:
    await auth_service.get_or_create_user(1007)
    await auth_service.request_email_verification(1007, f"user1007@{ALLOWED_DOMAIN}")
    with pytest.raises(OtpRequestTooSoon):
        await auth_service.request_email_verification(1007, f"user1007@{ALLOWED_DOMAIN}")
    assert len(email_sender.sent) == 1


async def test_otp_request_hourly_rate_limit(
    auth_service, email_sender, database, settings
) -> None:
    await auth_service.get_or_create_user(1016)
    for _ in range(settings.otp_max_requests_per_hour):
        await auth_service.request_email_verification(1016, f"user1016@{ALLOWED_DOMAIN}")
        async with database.session_factory() as session:
            async with session.begin():
                rows = (await session.execute(select(EmailVerification))).scalars().all()
                for row in rows:
                    row.created_at = datetime.now(UTC) - timedelta(minutes=2)

    with pytest.raises(RateLimitExceeded):
        await auth_service.request_email_verification(1016, f"user1016@{ALLOWED_DOMAIN}")


async def test_new_otp_invalidates_previous(auth_service, email_sender, database) -> None:
    await auth_service.get_or_create_user(1008)
    await auth_service.request_email_verification(1008, f"user1008@{ALLOWED_DOMAIN}")
    first_otp = email_sender.sent[0]["otp"]

    async with database.session_factory() as session:
        async with session.begin():
            rows = (await session.execute(select(EmailVerification))).scalars().all()
            assert len(rows) == 1
            rows[0].created_at = datetime.now(UTC) - timedelta(minutes=5)

    await auth_service.request_email_verification(1008, f"user1008@{ALLOWED_DOMAIN}")
    assert len(email_sender.sent) == 2
    second_otp = email_sender.sent[1]["otp"]

    if first_otp != second_otp:
        with pytest.raises(InvalidOtp):
            await auth_service.verify_email(1008, first_otp)
    user = await auth_service.verify_email(1008, second_otp)
    assert user.email_verified
    assert user.email == f"user1008@{ALLOWED_DOMAIN}"


async def test_wrong_otp_increments_attempts_and_locks(
    auth_service, email_sender, settings
) -> None:
    await auth_service.get_or_create_user(1009)
    await auth_service.request_email_verification(1009, f"user1009@{ALLOWED_DOMAIN}")
    correct = email_sender.sent[0]["otp"]
    wrong = "000000" if correct != "000000" else "111111"

    for attempt in range(settings.otp_max_attempts):
        with pytest.raises(InvalidOtp) as exc_info:
            await auth_service.verify_email(1009, wrong)
        if attempt < settings.otp_max_attempts - 1:
            assert "Sisa percobaan" in str(exc_info.value)

    with pytest.raises(InvalidOtp):
        await auth_service.verify_email(1009, correct)

    user = await auth_service.get_user_by_telegram_id(1009)
    assert user is not None
    assert user.email_verified is False


async def test_expired_otp_rejected(auth_service, email_sender, database) -> None:
    await auth_service.get_or_create_user(1010)
    await auth_service.request_email_verification(1010, f"user1010@{ALLOWED_DOMAIN}")
    otp = email_sender.sent[0]["otp"]

    async with database.session_factory() as session:
        async with session.begin():
            row = (await session.execute(select(EmailVerification))).scalar_one()
            row.expires_at = datetime.now(UTC) - timedelta(seconds=1)

    with pytest.raises(InvalidOtp, match="kedaluwarsa"):
        await auth_service.verify_email(1010, otp)


async def test_otp_cannot_be_reused(auth_service, email_sender) -> None:
    await auth_service.get_or_create_user(1011)
    await auth_service.request_email_verification(1011, f"user1011@{ALLOWED_DOMAIN}")
    otp = email_sender.sent[0]["otp"]
    await auth_service.verify_email(1011, otp)
    with pytest.raises(InvalidOtp):
        await auth_service.verify_email(1011, otp)


async def test_email_delivery_failure_does_not_verify_user(auth_service, email_sender) -> None:
    await auth_service.get_or_create_user(1012)
    email_sender.failure = EmailDeliveryError("smtp down")
    with pytest.raises(EmailDeliveryError):
        await auth_service.request_email_verification(1012, f"user1012@{ALLOWED_DOMAIN}")

    user = await auth_service.get_user_by_telegram_id(1012)
    assert user is not None
    assert user.email_verified is False
    with pytest.raises(InvalidOtp):
        await auth_service.verify_email(1012, "123456")


async def test_duplicate_email_at_verification_time_rejected(
    auth_service, email_sender, database
) -> None:
    await auth_service.get_or_create_user(1013)
    first = await auth_service.get_or_create_user(1014)
    await auth_service.request_email_verification(1013, f"shared@{ALLOWED_DOMAIN}")
    otp_first = email_sender.sent[0]["otp"]

    await auth_service.request_email_verification(1014, f"other@{ALLOWED_DOMAIN}")
    otp_second = email_sender.sent[1]["otp"]
    await auth_service.verify_email(1014, otp_second)

    # Simulate the email getting claimed before the first user verifies.
    async with database.session_factory() as session:
        async with session.begin():
            row = await session.get(type(first), first.id)
            assert row is not None
            row.email = f"shared@{ALLOWED_DOMAIN}"

    with pytest.raises(EmailAlreadyRegistered):
        await auth_service.verify_email(1013, otp_first)


async def test_delete_account_cascades(auth_service, make_user, database) -> None:
    user = await make_user(1015)
    await auth_service.delete_account(1015)
    assert await auth_service.get_user_by_telegram_id(1015) is None
    async with database.session_factory() as session:
        from app.database.models import Profile

        profile = (
            await session.execute(select(Profile).where(Profile.user_id == user.id))
        ).scalar_one_or_none()
        assert profile is None


async def test_verified_user_keeps_status_and_cannot_request_otp_again(
    auth_service, make_user, email_sender
) -> None:
    user = await make_user(1020, create_profile=False)
    assert user.email_verified is True
    assert len(email_sender.sent) == 1

    returned = await auth_service.get_or_create_user(1020)
    assert returned.id == user.id
    assert returned.email_verified is True
    assert returned.email == f"user1020@{ALLOWED_DOMAIN}"
    assert len(email_sender.sent) == 1

    with pytest.raises(ValidationError, match="sudah terverifikasi"):
        await auth_service.request_email_verification(1020, f"other1020@{ALLOWED_DOMAIN}")
    assert len(email_sender.sent) == 1


async def test_delete_account_removes_verification_and_all_related_data(
    auth_service, make_user, likes_service, moderation_service, database
) -> None:
    alice = await make_user(1021, name="Alice")
    bob = await make_user(1022, name="Bob")
    charlie = await make_user(1023, name="Charlie")

    await likes_service.like_user(alice.id, bob.id)
    await likes_service.like_user(bob.id, alice.id)
    await likes_service.pass_user(alice.id, charlie.id)
    await moderation_service.block_user(alice.id, charlie.id)
    await moderation_service.report_user(alice.id, bob.id, "spam", "test laporan")

    await auth_service.delete_account(alice.telegram_id)

    assert await auth_service.get_user_by_telegram_id(alice.telegram_id) is None
    assert await auth_service.get_user_by_id(bob.id) is not None
    assert await auth_service.get_user_by_id(charlie.id) is not None

    checks = [
        (Profile, Profile.user_id == alice.id),
        (EmailVerification, EmailVerification.user_id == alice.id),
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


async def test_deleted_user_must_complete_otp_registration_from_scratch(
    auth_service, make_user, email_sender
) -> None:
    old_user = await make_user(1024, create_profile=False)
    old_email = old_user.email
    assert old_email is not None
    old_otp = email_sender.sent[-1]["otp"]

    await auth_service.delete_account(1024)
    assert await auth_service.get_user_by_telegram_id(1024) is None

    new_user = await auth_service.get_or_create_user(1024)
    assert new_user.id != old_user.id
    assert new_user.email is None
    assert new_user.email_verified is False
    with pytest.raises(InvalidOtp):
        await auth_service.verify_email(1024, old_otp)

    sent_before = len(email_sender.sent)
    await auth_service.request_email_verification(1024, old_email)
    assert len(email_sender.sent) == sent_before + 1
    new_otp = email_sender.sent[-1]["otp"]

    verified = await auth_service.verify_email(1024, new_otp)
    assert verified.id == new_user.id
    assert verified.email == old_email
    assert verified.email_verified is True
