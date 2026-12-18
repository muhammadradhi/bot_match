"""SMTP email delivery adapter."""

from __future__ import annotations

from email.message import EmailMessage
from email.utils import formataddr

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
        from_name: str | None = None,
        starttls: bool = True,
        use_tls: bool = False,
        timeout_seconds: int = 15,
    ) -> None:
        cleaned_host = (host or "").strip()
        cleaned_from_email = (from_email or "").strip()
        cleaned_username = (username or "").strip() or None
        cleaned_password = password or None
        cleaned_from_name = (from_name or "").strip() or None

        if not cleaned_host or not cleaned_from_email:
            raise EmailDeliveryError("SMTP configuration is incomplete")
        if (cleaned_username is None) != (cleaned_password is None):
            raise EmailDeliveryError("SMTP username and password must be configured together")
        if starttls and use_tls:
            raise EmailDeliveryError("SMTP_STARTTLS and SMTP_USE_TLS cannot both be enabled")
        if cleaned_from_name is not None and (
            "\r" in cleaned_from_name or "\n" in cleaned_from_name
        ):
            raise EmailDeliveryError("SMTP sender name contains invalid characters")
        if timeout_seconds <= 0:
            raise EmailDeliveryError("SMTP timeout must be positive")

        self._host = cleaned_host
        self._port = port
        self._username = cleaned_username
        self._password = cleaned_password
        self._from_email = cleaned_from_email
        self._from_name = cleaned_from_name
        self._starttls = starttls
        self._use_tls = use_tls
        self._timeout = timeout_seconds

    async def send_otp(self, to_email: str, otp: str, expires_in_seconds: int) -> None:
        minutes = max(1, expires_in_seconds // 60)
        message = EmailMessage()
        message["From"] = (
            formataddr((self._from_name, self._from_email)) if self._from_name else self._from_email
        )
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
                use_tls=self._use_tls,
                timeout=self._timeout,
            )
        except Exception as exc:  # noqa: BLE001 - adapter boundary
            raise EmailDeliveryError("Failed to deliver verification email") from exc
