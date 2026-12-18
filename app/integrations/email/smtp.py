"""SMTP email delivery adapter."""

from __future__ import annotations

from email.message import EmailMessage

import aiosmtplib

from app.core.exceptions import EmailDeliveryError
from app.integrations.email.base import EmailSender


class SmtpEmailSender(EmailSender):
    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str | None,
        password: str | None,
        from_email: str,
        starttls: bool = True,
        timeout_seconds: int = 15,
    ) -> None:
        self._host = host
        self._port = port
        self._username = username or None
        self._password = password or None
        self._from_email = from_email
        self._starttls = starttls
        self._timeout = timeout_seconds

    async def send_otp(self, to_email: str, otp: str, expires_in_seconds: int) -> None:
        minutes = max(1, expires_in_seconds // 60)
        message = EmailMessage()
        message["From"] = self._from_email
        message["To"] = to_email
        message["Subject"] = "Kode verifikasi TelMatch"
        message.set_content(
            "Halo,\n\n"
            f"Kode verifikasi TelMatch kamu: {otp}\n\n"
            f"Kode berlaku selama {minutes} menit. "
            "Jangan bagikan kode ini kepada siapa pun.\n"
        )
        try:
            await aiosmtplib.send(
                message,
                hostname=self._host,
                port=self._port,
                username=self._username,
                password=self._password,
                start_tls=self._starttls,
                timeout=self._timeout,
            )
        except Exception as exc:  # noqa: BLE001 - adapter boundary
            raise EmailDeliveryError("Failed to deliver verification email") from exc
