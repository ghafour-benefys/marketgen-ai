"""Adresses de connexion et de diffusion. Seuls les réglages publics vont à l'interface."""

import re
from ipaddress import ip_address
from urllib.parse import urlsplit

from app.core.config import Settings
from app.modules.social.schemas import SocialSetup


def _url(value: str | None, *, callback: bool = False, origin: bool = False) -> str | None:
    """Refuse notamment les adresses privées, les identifiants et les paramètres secrets."""
    value = (value or "").strip()
    if not value or re.search(r"[?#\\\s\x00-\x1f\x7f]", value):
        return None
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").rstrip(".")
        if not host or parts.username is not None or parts.port == 0:
            return None
    except ValueError:
        return None
    if origin and parts.path not in ("", "/"):
        return None
    try:
        address = ip_address(host)
    except ValueError:
        loopback = host == "localhost"
        public = (
            "." in host
            and not host.endswith((".localhost", ".local", ".internal"))
            and not re.fullmatch(r"[0-9.]+", host)
            and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", s) for s in host.split("."))
        )
    else:
        loopback = address.is_loopback
        public = address.is_global and not address.is_multicast
    if callback and loopback and parts.scheme in ("http", "https"):
        return value
    if not public or parts.scheme != "https":
        return None
    return value if callback else value.rstrip("/")


def _missing(prefix: str, app_id: str | None, secret: str | None) -> list[str]:
    return [
        f"{prefix}_{name}"
        for name, value in (("APP_ID", app_id), ("APP_SECRET", secret))
        if not (value or "").strip()
    ]


def social_setup(settings: Settings) -> SocialSetup:
    fb = _missing("META", settings.meta_app_id, settings.meta_app_secret)
    ig = _missing("INSTAGRAM", settings.instagram_app_id, settings.instagram_app_secret)
    warnings = []
    local = bool((settings.social_public_url or "").strip())
    if local:
        base = _url(settings.social_public_url, origin=True)
        if settings.environment.strip().lower() == "production":
            base = None
            warnings.append("Désactivez SOCIAL_PUBLIC_URL en production. Utilisez les URL dédiées.")
        elif settings.api_prefix != "/api/v1":
            base = None
            warnings.append("Le relais local requiert le préfixe API /api/v1.")
        elif not base:
            warnings.append("SOCIAL_PUBLIC_URL doit être une origine HTTPS publique sans chemin.")
        if not base:
            fb.append("SOCIAL_PUBLIC_URL")
            ig.append("SOCIAL_PUBLIC_URL")
        facebook = instagram = f"{base}/Reseaux" if base else None
    else:
        facebook = _url(settings.meta_redirect_uri, callback=True)
        instagram = _url(settings.instagram_redirect_uri, callback=True)
        base = _url(settings.public_api_url)
        for prefix, raw, uri, missing in (
            ("META", settings.meta_redirect_uri, facebook, fb),
            ("INSTAGRAM", settings.instagram_redirect_uri, instagram, ig),
        ):
            if not uri:
                missing.append(f"{prefix}_REDIRECT_URI")
                if raw:
                    warnings.append(f"Vérifiez {prefix}_REDIRECT_URI, l’adresse est invalide.")
        if base and base.endswith(settings.api_prefix):
            base = None
        if not base:
            warnings.append(
                "Pour publier sur Instagram, renseignez PUBLIC_API_URL avec l’adresse HTTPS "
                "publique du serveur sans /api/v1, ou utilisez le relais local."
            )
    return SocialSetup(
        local_mode=local,
        facebook_redirect_uri=facebook,
        instagram_redirect_uri=instagram,
        public_api_url=base,
        facebook_missing=fb,
        instagram_missing=ig,
        warnings=warnings,
    )
