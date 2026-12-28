"""Application-level exceptions.

Services raise these to communicate expected failures without leaking
infrastructure details to Telegram handlers.
"""

from __future__ import annotations


class TelMatchError(Exception):
    """Base class for expected application errors."""


class ValidationError(TelMatchError):
    """User-provided data failed validation."""


class VerificationRequired(TelMatchError):
    """Operation requires an APPROVED Campus Outfit student verification."""


class VerificationPending(TelMatchError):
    """A Campus Outfit submission is already waiting for review."""


class VerificationRejected(TelMatchError):
    """The latest Campus Outfit submission was rejected."""


class VerificationConsentRequired(ValidationError):
    """User has not explicitly consented to Campus Outfit evidence collection."""


class VerificationAlreadyDecided(ValidationError):
    """The Campus Outfit submission has already been reviewed."""


class VerificationNotFound(TelMatchError):
    """User has not submitted a Campus Outfit verification."""


class VerificationStorageError(TelMatchError):
    """Private storage of verification evidence failed."""


class ProfileNotFound(TelMatchError):
    """User has no completed profile."""


class ProfileIncomplete(TelMatchError):
    """User profile has not been completed."""


class UserNotFound(TelMatchError):
    """User does not exist."""


class AccountInactive(TelMatchError):
    """Account is suspended or banned."""


class UsernameRequired(TelMatchError):
    """User must have a Telegram username to complete profile or access discovery."""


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


class FeedbackNotFound(TelMatchError):
    """User feedback record does not exist."""


class AdminRequired(TelMatchError):
    """Administrative authorization is required."""


class AdminConflict(AdminRequired):
    """Admin attempted a moderation action conflicting with their own account."""
