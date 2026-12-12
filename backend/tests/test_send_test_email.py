"""Script d'e-mail de test : configuration affichée sans le mot de passe, échecs clairs."""

from scripts import send_test_email

from app.core.config import get_settings
from app.core.mailer import MailerError, SmtpMailer


async def test_script_stops_when_smtp_is_not_configured(settings, capsys):
    settings("smtp_host", "")
    assert await send_test_email.run("alice@example.com") == 1
    assert "SMTP_HOST est vide" in capsys.readouterr().out


async def test_script_sends_and_never_prints_the_password(settings, capsys, monkeypatch):
    settings("smtp_host", "smtp.example.com")
    settings("smtp_user", "resend")
    settings("smtp_password", "mot-de-passe-tres-secret")
    settings("smtp_from", "bonjour@example.com")
    sent = []

    async def fake_send(self, to, subject, body):
        sent.append((to, subject))

    monkeypatch.setattr(SmtpMailer, "send", fake_send)
    assert await send_test_email.run("alice@example.com") == 0
    output = capsys.readouterr().out
    assert sent == [("alice@example.com", "MarketGen AI — e-mail de test")]
    assert "OK : message accepté par smtp.example.com" in output
    assert "mot-de-passe-tres-secret" not in output
    assert get_settings().smtp_password == "mot-de-passe-tres-secret"

    async def refused(self, to, subject, body):
        raise MailerError("refus")

    monkeypatch.setattr(SmtpMailer, "send", refused)
    assert await send_test_email.run("alice@example.com") == 1
    assert "a refusé l'envoi" in capsys.readouterr().out
