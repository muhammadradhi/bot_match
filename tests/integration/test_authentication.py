from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.exceptions import (
    EmailAlreadyRegistered,
    EmailDeliveryError,
    EmailDomainNotAllowed,
    InvalidOtp,
    OtpRequestTooSoon,
    RateLimitExceeded,
    ValidationError,
)
from app.database.models import EmailVerification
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
