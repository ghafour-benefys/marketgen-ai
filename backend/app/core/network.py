"""Adresse IP du visiteur.

L'API n'est jointe que par le service Streamlit (elle n'est pas publiée sur Internet) :
c'est lui qui transmet l'adresse du navigateur dans l'en-tête X-Forwarded-For.
"""

from fastapi import Request


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for", "")
    first = forwarded.split(",")[0].strip()
    if first:
        return first[:64]
    return request.client.host[:64] if request.client else None
