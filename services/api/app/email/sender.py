from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formataddr

from app.config import Settings

logger = logging.getLogger(__name__)


@dataclass
class SentEmail:
    to: str
    subject: str
    text: str


class EmailSender:
    async def send(self, *, to: str, subject: str, text: str) -> None:
        raise NotImplementedError


@dataclass
class NullEmailSender(EmailSender):
    """Records messages without sending; used when SMTP is not configured or in tests."""

    sent: list[SentEmail] = field(default_factory=list)

    async def send(self, *, to: str, subject: str, text: str) -> None:
        self.sent.append(SentEmail(to=to, subject=subject, text=text))
        logger.info("email not sent (SMTP not configured): to=%s subject=%s", to, subject)


class SmtpEmailSender(EmailSender):
    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str | None,
        password: str | None,
        from_addr: str,
        from_name: str = "Second Brain",
        starttls: bool = True,
        use_ssl: bool = False,
        timeout: float = 15.0,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.from_addr = from_addr
        self.from_name = from_name
        self.starttls = starttls
        self.use_ssl = use_ssl
        self.timeout = timeout

    def _send_sync(self, to: str, subject: str, text: str) -> None:
        message = EmailMessage()
        message["From"] = formataddr((self.from_name, self.from_addr))
        message["To"] = to
        message["Subject"] = subject
        message.set_content(text)
        context = ssl.create_default_context()
        if self.use_ssl:
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                self.host, self.port, timeout=self.timeout, context=context
            )
        else:
            client = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
        try:
            client.ehlo()
            if not self.use_ssl and self.starttls:
                client.starttls(context=context)
                client.ehlo()
            if self.username:
                client.login(self.username, self.password or "")
            client.send_message(message)
        finally:
            try:
                client.quit()
            except Exception:  # noqa: BLE001
                client.close()

    async def send(self, *, to: str, subject: str, text: str) -> None:
        await asyncio.to_thread(self._send_sync, to, subject, text)


def build_email_sender(settings: Settings) -> EmailSender:
    if settings.smtp_host and settings.smtp_from:
        return SmtpEmailSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            from_addr=settings.smtp_from,
            from_name=settings.smtp_from_name,
            starttls=settings.smtp_starttls,
            use_ssl=settings.smtp_ssl,
            timeout=settings.smtp_timeout_seconds,
        )
    return NullEmailSender()


async def send_email_safely(
    sender: EmailSender, *, to: str, subject: str, text: str
) -> bool:
    try:
        await sender.send(to=to, subject=subject, text=text)
        return True
    except Exception:  # noqa: BLE001
        logger.warning("email delivery failed for %s (subject=%s)", to, subject)
        return False
