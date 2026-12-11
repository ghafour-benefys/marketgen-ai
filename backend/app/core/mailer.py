"""Envoi d'e-mails transactionnels (codes de vérification et de réinitialisation).

Avec SMTP_HOST, le message part par SMTP. Sans, il est écrit dans les logs du serveur
pour le développement local ; en production, c'est une erreur de configuration.
"""

import logging
import smtplib
from email.message import EmailMessage
from typing import Annotated, Protocol

from fastapi import Depends
from fastapi.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class MailerError(Exception):
    """L'e-mail n'a pas pu être envoyé."""


class Mailer(Protocol):
    async def send(self, to: str, subject: str, body: str) -> None: ...


class SmtpMailer:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _send(self, to: str, subject: str, body: str) -> None:
        settings = self._settings
        message = EmailMessage()
        message["From"] = settings.smtp_from or settings.smtp_user or "no-reply@localhost"
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_starttls:
                server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password or "")
            server.send_message(message)

    async def send(self, to: str, subject: str, body: str) -> None:
        try:
            await run_in_threadpool(self._send, to, subject, body)
        except (OSError, smtplib.SMTPException) as error:
            logger.exception("Envoi d'e-mail impossible")
            raise MailerError(
                "L'e-mail n'a pas pu être envoyé. Réessayez dans un instant."
            ) from error


class LogMailer:
    """Développement local sans SMTP : le message est écrit dans les logs du serveur."""

    async def send(self, to: str, subject: str, body: str) -> None:
        logger.warning("E-mail non envoyé (SMTP non configuré) — à %s — %s\n%s", to, subject, body)


class UnconfiguredMailer:
    """Production sans SMTP : aucun code ne doit finir dans les logs, l'envoi échoue."""

    async def send(self, to: str, subject: str, body: str) -> None:
        logger.error("SMTP_HOST manquant : e-mail « %s » non envoyé.", subject)
        raise MailerError("L'envoi d'e-mails n'est pas configuré sur ce serveur.")


def get_mailer() -> Mailer:
    settings = get_settings()
    if settings.smtp_host:
        return SmtpMailer(settings)
    if settings.environment.strip().lower() == "production":
        return UnconfiguredMailer()
    return LogMailer()


MailerDep = Annotated[Mailer, Depends(get_mailer)]
