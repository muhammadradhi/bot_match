"""Email sender adapter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod


class EmailSender(ABC):
    """Sends verification OTP messages to users."""

    @abstractmethod
    async def send_otp(self, to_email: str, otp: str, expires_in_seconds: int) -> None:
        """Deliver an OTP message.

        Must raise ``app.core.exceptions.EmailDeliveryError`` on failure and
        must never report success when delivery did not happen.
        """
        raise NotImplementedError
