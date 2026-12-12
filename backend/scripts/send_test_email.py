"""Envoi d'un e-mail de test avec la configuration SMTP du serveur.

    docker compose exec api python -m scripts.send_test_email vous@exemple.com

Affiche la configuration lue (jamais le mot de passe), envoie un message, puis dit si
le serveur SMTP l'a accepté. À lancer après avoir rempli SMTP_HOST, SMTP_PORT, SMTP_USER,
SMTP_PASSWORD et SMTP_FROM dans .env et relancé `docker compose up -d`.
"""

import asyncio
import sys
from datetime import datetime

from app.core.config import get_settings
from app.core.mailer import MailerError, SmtpMailer


def describe(settings) -> list[str]:
    password = "renseigné" if settings.smtp_password else "VIDE"
    return [
        f"SMTP_HOST     : {settings.smtp_host or 'VIDE'}",
        f"SMTP_PORT     : {settings.smtp_port}",
        f"STARTTLS      : {'oui' if settings.smtp_starttls else 'non'}",
        f"SMTP_USER     : {settings.smtp_user or 'VIDE'}",
        f"SMTP_PASSWORD : {password}",
        f"SMTP_FROM     : {settings.smtp_from or 'VIDE'}",
    ]


async def run(recipient: str) -> int:
    settings = get_settings()
    print("\n".join(describe(settings)))
    if not settings.smtp_host:
        print("\nÉCHEC : SMTP_HOST est vide. Remplissez les variables SMTP dans .env,")
        print("relancez `docker compose up -d`, puis relancez ce script.")
        return 1
    if not settings.smtp_from:
        print("\nAttention : SMTP_FROM est vide ; la plupart des services refusent l'envoi")
        print("sans une adresse d'expéditeur validée chez eux.")
    moment = datetime.now().strftime("%d/%m/%Y à %H:%M:%S")
    try:
        await SmtpMailer(settings).send(
            recipient,
            "MarketGen AI — e-mail de test",
            f"Ceci est un e-mail de test envoyé le {moment}.\n\n"
            "Si vous le lisez, l'envoi des codes de vérification et de réinitialisation "
            "fonctionne.\n",
        )
    except MailerError:
        print(f"\nÉCHEC : le serveur SMTP a refusé l'envoi à {recipient}.")
        print("Le détail de l'erreur est affiché ci-dessus (identifiants, expéditeur, port).")
        return 1
    print(f"\nOK : message accepté par {settings.smtp_host} pour {recipient}.")
    print("Vérifiez la boîte de réception (et le dossier des indésirables).")
    return 0


def main() -> int:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        print("Usage : python -m scripts.send_test_email adresse@exemple.com")
        return 2
    return asyncio.run(run(sys.argv[1]))


if __name__ == "__main__":
    sys.exit(main())
