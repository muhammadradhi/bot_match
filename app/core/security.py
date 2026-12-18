"""Security helpers: OTP generation and hashing."""

from __future__ import annotations

import hashlib
import hmac
import secrets

from app.core.constants import OTP_LENGTH


def generate_otp() -> str:
    """Generate a cryptographically secure numeric OTP."""
    upper_bound = 10**OTP_LENGTH
    return f"{secrets.randbelow(upper_bound):0{OTP_LENGTH}d}"


def hash_otp(secret_key: str, user_id: int, otp: str) -> str:
    """Keyed hash so plaintext OTP values are never stored."""
    message = f"{user_id}:{otp}".encode()
    return hmac.new(secret_key.encode(), message, hashlib.sha256).hexdigest()


def verify_otp_hash(secret_key: str, user_id: int, otp: str, expected_hash: str) -> bool:
    candidate = hash_otp(secret_key, user_id, otp)
    return hmac.compare_digest(candidate, expected_hash)
