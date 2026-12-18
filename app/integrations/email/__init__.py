"""Email delivery adapters."""

from app.integrations.email.base import EmailSender
from app.integrations.email.factory import build_email_sender
from app.integrations.email.smtp import SmtpEmailSender

__all__ = ["EmailSender", "SmtpEmailSender", "build_email_sender"]
