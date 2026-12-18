"""Development-only console email sender.

Prints the OTP to stdout instead of sending email. It is rejected by
configuration in ``APP_ENV=production``.
"""

from __future__ import annotations

import sys

from app.integrations.email.base import EmailSender


class ConsoleEmailSender(EmailSender):
    async def send_otp(self, to_email: str, otp: str, expires_in_seconds: int) -> None:
        print(  # noqa: T201 - explicit development-only transport
            f"[DEV EMAIL] to={to_email} otp={otp} expires_in={expires_in_seconds}s",
            file=sys.stdout,
            flush=True,
        )
