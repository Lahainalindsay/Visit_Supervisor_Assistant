"""SMTP helper for sending Zoom meeting invitations."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Iterable

from .config import EmailConfig


class EmailSender:
    """Send meeting invitations via SMTP."""

    def __init__(self, config: EmailConfig) -> None:
        self._config = config

    def send_invite(self, subject: str, body: str, recipients: Iterable[str]) -> None:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self._config.from_address
        message["To"] = ", ".join(recipients)
        message.set_content(body)

        if self._config.use_tls:
            with smtplib.SMTP(self._config.smtp_host, self._config.smtp_port) as server:
                server.starttls()
                server.login(self._config.smtp_username, self._config.smtp_password)
                server.send_message(message)
        else:
            with smtplib.SMTP_SSL(self._config.smtp_host, self._config.smtp_port) as server:
                server.login(self._config.smtp_username, self._config.smtp_password)
                server.send_message(message)
