"""Email sender factory based on configuration."""

from __future__ import annotations

from app.core.config import Settings
from app.core.exceptions import EmailDeliveryError
from app.integrations.email.base import EmailSender
from app.integrations.email.console import ConsoleEmailSender
from app.integrations.email.smtp import SmtpEmailSender


def build_email_sender(settings: Settings) -> EmailSender:
    if settings.email_backend == "console":
        return ConsoleEmailSender()
    if not settings.smtp_host or not settings.smtp_from_email:
        raise EmailDeliveryError("SMTP settings are incomplete")
    return SmtpEmailSender(
        host=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_username,
        password=(
            settings.smtp_password.get_secret_value()
            if settings.smtp_password is not None
            else None
        ),
        from_email=str(settings.smtp_from_email),
        starttls=settings.smtp_starttls,
        timeout_seconds=settings.smtp_timeout_seconds,
    )
