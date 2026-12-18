from __future__ import annotations

from email.utils import parseaddr

import aiosmtplib
import pytest

from app.core.config import Settings
from app.core.exceptions import EmailDeliveryError
from app.integrations.email.console import ConsoleEmailSender
from app.integrations.email.factory import build_email_sender
from app.integrations.email.smtp import SmtpEmailSender

SMTP_PASSWORD = "super-secret-smtp-password-123"


def _base_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "bot_token": "123456:TEST-TOKEN",
        "database_url": "postgresql+asyncpg://localhost/test",
        "secret_key": "test-secret-key-0123456789abcdef",
        "allowed_email_domains": ["student.telkomuniversity.ac.id"],
        "email_backend": "smtp",
        "smtp_host": "smtp.example.test",
        "smtp_port": 587,
        "smtp_username": "smtp-user",
        "smtp_password": SMTP_PASSWORD,
        "smtp_from_email": "no-reply@example.com",
        "smtp_from_name": "TelMatch",
        "smtp_starttls": True,
        "smtp_use_tls": False,
        "smtp_timeout_seconds": 15,
    }
    values.update(overrides)
    return Settings(**values)


async def test_smtp_sender_delivers_otp_message(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[object, dict[str, object]]] = []

    async def fake_send(message: object, **kwargs: object) -> tuple[dict[str, object], str]:
        calls.append((message, kwargs))
        return {}, "250 OK"

    monkeypatch.setattr("app.integrations.email.smtp.aiosmtplib.send", fake_send)

    sender = build_email_sender(_base_settings())
    assert isinstance(sender, SmtpEmailSender)
    await sender.send_otp("student@student.telkomuniversity.ac.id", "654321", 300)

    assert len(calls) == 1
    message, kwargs = calls[0]
    assert parseaddr(message["From"]) == ("TelMatch", "no-reply@example.com")
    assert message["To"] == "student@student.telkomuniversity.ac.id"
    assert message["Subject"] == "Kode verifikasi TelMatch"
    body = message.get_content()
    assert "654321" in body
    assert "5 menit" in body
    assert kwargs == {
        "hostname": "smtp.example.test",
        "port": 587,
        "username": "smtp-user",
        "password": SMTP_PASSWORD,
        "start_tls": True,
        "use_tls": False,
        "timeout": 15,
    }


async def test_smtp_sender_uses_implicit_tls_when_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    async def fake_send(message: object, **kwargs: object) -> tuple[dict[str, object], str]:
        calls.append(kwargs)
        return {}, "250 OK"

    monkeypatch.setattr("app.integrations.email.smtp.aiosmtplib.send", fake_send)

    sender = build_email_sender(
        _base_settings(smtp_port=465, smtp_starttls=False, smtp_use_tls=True)
    )
    await sender.send_otp("student@student.telkomuniversity.ac.id", "123456", 300)

    assert calls[0]["port"] == 465
    assert calls[0]["start_tls"] is False
    assert calls[0]["use_tls"] is True


async def test_smtp_sender_raises_on_connection_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_send(message: object, **kwargs: object) -> None:
        raise aiosmtplib.SMTPConnectError("connection refused")

    monkeypatch.setattr("app.integrations.email.smtp.aiosmtplib.send", fake_send)

    sender = build_email_sender(_base_settings())
    with pytest.raises(EmailDeliveryError) as exc_info:
        await sender.send_otp("student@student.telkomuniversity.ac.id", "123456", 300)

    assert SMTP_PASSWORD not in str(exc_info.value)
    assert "123456" not in str(exc_info.value)


async def test_smtp_sender_raises_on_authentication_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_send(message: object, **kwargs: object) -> None:
        raise aiosmtplib.SMTPAuthenticationError(535, "authentication failed")

    monkeypatch.setattr("app.integrations.email.smtp.aiosmtplib.send", fake_send)

    sender = build_email_sender(_base_settings())
    with pytest.raises(EmailDeliveryError) as exc_info:
        await sender.send_otp("student@student.telkomuniversity.ac.id", "123456", 300)

    assert SMTP_PASSWORD not in str(exc_info.value)
    assert str(exc_info.value) == "Failed to deliver verification email"


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"host": "", "from_email": "no-reply@example.com"}, "incomplete"),
        ({"host": "smtp.example.test", "from_email": ""}, "incomplete"),
        (
            {"username": "smtp-user", "password": None},
            "username and password",
        ),
        (
            {"username": None, "password": SMTP_PASSWORD},
            "username and password",
        ),
        ({"starttls": True, "use_tls": True}, "cannot both"),
        ({"timeout_seconds": 0}, "timeout"),
    ],
)
def test_smtp_sender_rejects_incomplete_configuration(
    kwargs: dict[str, object], message: str
) -> None:
    params: dict[str, object] = {
        "host": "smtp.example.test",
        "port": 587,
        "username": "smtp-user",
        "password": SMTP_PASSWORD,
        "from_email": "no-reply@example.com",
        "from_name": "TelMatch",
        "starttls": True,
        "use_tls": False,
        "timeout_seconds": 15,
    }
    params.update(kwargs)
    with pytest.raises(EmailDeliveryError, match=message):
        SmtpEmailSender(**params)  # type: ignore[arg-type]


async def test_console_backend_still_works(
    capsys: pytest.CaptureFixture[str],
) -> None:
    sender = build_email_sender(
        _base_settings(
            email_backend="console",
            smtp_host=None,
            smtp_username=None,
            smtp_password=None,
            smtp_from_email=None,
        )
    )
    assert isinstance(sender, ConsoleEmailSender)
    await sender.send_otp("student@student.telkomuniversity.ac.id", "123456", 300)

    output = capsys.readouterr().out
    assert "student@student.telkomuniversity.ac.id" in output
    assert "123456" in output
