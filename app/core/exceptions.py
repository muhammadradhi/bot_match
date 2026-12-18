"""Application-level exceptions.

Services raise these to communicate expected failures without leaking
infrastructure details to Telegram handlers.
"""

from __future__ import annotations


class TelMatchError(Exception):
    """Base class for expected application errors."""


class ValidationError(TelMatchError):
    """User-provided data failed validation."""


class EmailDomainNotAllowed(ValidationError):
    """Email domain is not in the configured allowlist."""


class EmailAlreadyRegistered(ValidationError):
    """Email is already associated with another account."""


class EmailNotVerified(TelMatchError):
    """Operation requires a verified institutional email."""


class InvalidOtp(TelMatchError):
    """Submitted OTP is invalid, expired, or locked."""


class OtpRequestTooSoon(TelMatchError):
    """OTP resend cooldown has not elapsed."""


class EmailDeliveryError(TelMatchError):
    """Email provider failed to deliver the OTP message."""


class ProfileNotFound(TelMatchError):
    """User has no completed profile."""


class ProfileIncomplete(TelMatchError):
    """User profile has not been completed."""


class UserNotFound(TelMatchError):
    """User does not exist."""


class AccountInactive(TelMatchError):
    """Account is suspended or banned."""


class DiscoveryDisabled(TelMatchError):
    """Discovery visibility is disabled for the account."""


class SelfInteraction(TelMatchError):
    """User attempted to interact with themselves."""


class UserBlocked(TelMatchError):
    """Interaction is blocked by a block relation."""


class AlreadyPassed(TelMatchError):
    """User already passed this candidate."""


class RateLimitExceeded(TelMatchError):
    """Action rate limit was exceeded."""


class MatchNotFound(TelMatchError):
    """Match does not exist or does not belong to the user."""


class AlreadyReported(TelMatchError):
    """User already has an open report for this account."""


class AdminRequired(TelMatchError):
    """Administrative authorization is required."""
