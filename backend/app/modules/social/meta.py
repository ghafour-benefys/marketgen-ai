"""Clients de Meta : connexion, Pages et publication.

Deux portes d'entrée : `MetaClient` (Facebook Login : une Page, et le compte Instagram
professionnel relié à cette Page) et `InstagramClient` (connexion directe avec le compte
Instagram, sans Page). Instagram publie toujours en deux temps : création d'un conteneur
à partir d'une image publique en JPEG, puis publication.
"""

import asyncio
import logging
import re
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

logger = logging.getLogger(__name__)

SCOPES = (
    "pages_show_list",
    "pages_read_engagement",
    "pages_manage_posts",
    "instagram_basic",
    "instagram_content_publish",
)


class SocialError(Exception):
    """Échec côté Meta ou configuration manquante ; le message est affichable tel quel."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class Page:
    id: str
    name: str
    access_token: str
    instagram_id: str | None
    instagram_username: str | None


@dataclass(frozen=True)
class Published:
    external_id: str
    permalink: str | None


class MetaClient:
    def __init__(
        self,
        *,
        app_id: str,
        app_secret: str,
        redirect_uri: str,
        version: str = "v26.0",
        config_id: str | None = None,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
        poll_interval: float = 2.0,
    ) -> None:
        self.app_id = app_id
        self.app_secret = app_secret
        self.redirect_uri = redirect_uri
        self.version = version
        self.config_id = config_id
        self.poll_interval = poll_interval
        self._client = httpx.AsyncClient(
            base_url=f"https://graph.facebook.com/{version}",
            timeout=httpx.Timeout(timeout, connect=10.0),
            transport=transport,
        )

    # ----------------------------------------------------------------------- #
    # Appels
    # ----------------------------------------------------------------------- #
    async def _call(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = await self._client.request(method, path, **kwargs)
            payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            logger.warning("Appel Meta en échec (%s %s) : %s", method, path, type(error).__name__)
            raise SocialError(
                "Impossible de joindre Meta (Facebook / Instagram). Réessayez dans un instant."
            ) from error
        if not isinstance(payload, dict):
            raise SocialError("Réponse de Meta illisible. Réessayez dans un instant.")
        if response.status_code >= 400 or "error" in payload or "error_type" in payload:
            detail = payload.get("error", {}) if isinstance(payload, dict) else {}
            if not isinstance(detail, dict):
                detail = {}
            message = (
                detail.get("error_user_msg")
                or detail.get("message")
                or (payload.get("error_message") if isinstance(payload, dict) else None)
                or "erreur inconnue"
            )
            # Meta peut reprendre des paramètres dans le détail d'une erreur.
            message = str(message)
            private = ("client_secret", "code", "access_token", "fb_exchange_token", "image_url")
            for source in (kwargs.get("params", {}), kwargs.get("data", {})):
                for name in private:
                    if source.get(name):
                        value = re.escape(str(source[name]))
                        message = re.sub(rf"(?<!\w){value}(?!\w)", "[masqué]", message)
            logger.warning("Meta a refusé %s %s (code %s)", method, path, detail.get("code"))
            if detail.get("code") == 190:  # jeton expiré ou révoqué
                raise SocialError(
                    "La connexion à Facebook / Instagram a expiré ou a été retirée. "
                    "Reconnectez le compte dans « Réseaux ».",
                    status_code=409,
                )
            raise SocialError(f"Meta a refusé la demande : {message}")
        return payload

    # ----------------------------------------------------------------------- #
    # Connexion (OAuth)
    # ----------------------------------------------------------------------- #
    def login_url(self, state: str) -> str:
        # Avec « Facebook Login for Business », les autorisations sont celles de la
        # configuration de connexion : on envoie son identifiant à la place de la liste.
        asked = {"config_id": self.config_id} if self.config_id else {"scope": ",".join(SCOPES)}
        query = urlencode(
            {
                "client_id": self.app_id,
                "redirect_uri": self.redirect_uri,
                "state": state,
                **asked,
                "response_type": "code",
            }
        )
        return f"https://www.facebook.com/{self.version}/dialog/oauth?{query}"

    async def exchange_code(self, code: str) -> tuple[str, int | None]:
        """Code de retour -> jeton utilisateur longue durée et sa durée en secondes."""
        common = {"client_id": self.app_id, "client_secret": self.app_secret}
        short = await self._call(
            "GET",
            "/oauth/access_token",
            params={**common, "redirect_uri": self.redirect_uri, "code": code},
        )
        long = await self._call(
            "GET",
            "/oauth/access_token",
            params={
                **common,
                "grant_type": "fb_exchange_token",
                "fb_exchange_token": short["access_token"],
            },
        )
        return long["access_token"], long.get("expires_in")

    async def pages(self, user_token: str) -> list[Page]:
        payload = await self._call(
            "GET",
            "/me/accounts",
            params={
                "fields": "id,name,access_token,instagram_business_account{id,username}",
                "limit": 100,
                "access_token": user_token,
            },
        )
        pages = []
        for item in payload.get("data") or []:
            if not isinstance(item, dict) or not item.get("id") or not item.get("access_token"):
                continue
            instagram = item.get("instagram_business_account") or {}
            pages.append(
                Page(
                    id=str(item["id"]),
                    name=item.get("name", ""),
                    access_token=item["access_token"],
                    instagram_id=str(instagram["id"]) if instagram.get("id") else None,
                    instagram_username=instagram.get("username"),
                )
            )
        return pages

    async def revoke(self, user_token: str) -> None:
        """Retire les autorisations données à l'application (au mieux)."""
        try:
            await self._call("DELETE", "/me/permissions", params={"access_token": user_token})
        except SocialError:
            logger.warning("Retrait des autorisations Meta impossible ; liaison supprimée ici.")

    # ----------------------------------------------------------------------- #
    # Publication
    # ----------------------------------------------------------------------- #
    async def publish_facebook(
        self, page_id: str, page_token: str, text: str, image: bytes | None
    ) -> Published:
        if image:
            payload = await self._call(
                "POST",
                f"/{page_id}/photos",
                data={"caption": text, "access_token": page_token},
                files={"source": ("post.png", image, "image/png")},
            )
            external_id = str(payload.get("post_id") or payload["id"])
        else:
            payload = await self._call(
                "POST", f"/{page_id}/feed", data={"message": text, "access_token": page_token}
            )
            external_id = str(payload["id"])
        return Published(external_id, f"https://www.facebook.com/{external_id}")

    async def publish_instagram(
        self, instagram_id: str, page_token: str, caption: str, image_url: str
    ) -> Published:
        return await _publish_image(
            self._call, instagram_id, page_token, caption, image_url, self.poll_interval
        )


async def _publish_image(
    call, instagram_id: str, token: str, caption: str, image_url: str, poll_interval: float
) -> Published:
    """Publication Instagram en deux temps : conteneur (Meta télécharge l'image), puis envoi."""
    container = await call(
        "POST",
        f"/{instagram_id}/media",
        data={"image_url": image_url, "caption": caption, "access_token": token},
    )
    container_id = str(container["id"])
    for _ in range(15):  # Meta télécharge l'image avant de rendre le conteneur publiable
        status = await call(
            "GET",
            f"/{container_id}",
            params={"fields": "status_code", "access_token": token},
        )
        code = status.get("status_code")
        if code in ("FINISHED", "PUBLISHED"):
            break
        if code in ("ERROR", "EXPIRED"):
            raise SocialError("Instagram n'a pas pu préparer l'image de la publication.")
        await asyncio.sleep(poll_interval)
    else:
        raise SocialError("Instagram met trop de temps à préparer la publication. Réessayez.")
    media = await call(
        "POST",
        f"/{instagram_id}/media_publish",
        data={"creation_id": container_id, "access_token": token},
    )
    media_id = str(media["id"])
    permalink = None
    try:
        details = await call(
            "GET", f"/{media_id}", params={"fields": "permalink", "access_token": token}
        )
        permalink = details.get("permalink")
    except SocialError:  # la publication est faite ; le lien est un confort
        pass
    return Published(media_id, permalink)


INSTAGRAM_SCOPES = ("instagram_business_basic", "instagram_business_content_publish")


@dataclass(frozen=True)
class InstagramLogin:
    token: str
    expires_in: int | None
    user_id: str
    username: str | None


class InstagramClient(MetaClient):
    """Connexion directe avec un compte Instagram professionnel, sans Page Facebook
    (« Instagram API with Instagram Login »). L'identifiant et le secret sont ceux de la
    rubrique Instagram de l'application Meta, différents de ceux de Facebook Login."""

    GRAPH = "https://graph.instagram.com"
    TOKEN_URL = "https://api.instagram.com/oauth/access_token"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._client.base_url = httpx.URL(f"{self.GRAPH}/{self.version}/")

    def login_url(self, state: str) -> str:
        query = urlencode(
            {
                "client_id": self.app_id,
                "redirect_uri": self.redirect_uri,
                "response_type": "code",
                "scope": ",".join(INSTAGRAM_SCOPES),
                "state": state,
            }
        )
        return f"https://www.instagram.com/oauth/authorize?{query}"

    async def login(self, code: str) -> InstagramLogin:
        """Code de retour -> jeton longue durée (60 jours) et compte Instagram."""
        short = await self._call(
            "POST",
            self.TOKEN_URL,
            data={
                "client_id": self.app_id,
                "client_secret": self.app_secret,
                "grant_type": "authorization_code",
                "redirect_uri": self.redirect_uri,
                "code": code.removesuffix("#_"),
            },
        )
        short = _first(short)
        long = await self._call(
            "GET",
            f"{self.GRAPH}/access_token",
            params={
                "grant_type": "ig_exchange_token",
                "client_secret": self.app_secret,
                "access_token": short["access_token"],
            },
        )
        token = long["access_token"]
        profile = _first(
            await self._call(
                "GET", "/me", params={"fields": "user_id,username", "access_token": token}
            )
        )
        user_id = profile.get("user_id") or short.get("user_id")
        if not user_id:
            raise SocialError("Instagram n'a pas renvoyé l'identifiant du compte.")
        return InstagramLogin(token, long.get("expires_in"), str(user_id), profile.get("username"))

    async def refresh(self, token: str) -> tuple[str, int | None]:
        payload = await self._call(
            "GET",
            f"{self.GRAPH}/refresh_access_token",
            params={"grant_type": "ig_refresh_token", "access_token": token},
        )
        return payload["access_token"], payload.get("expires_in")

    async def publish(self, user_id: str, token: str, caption: str, image_url: str) -> Published:
        return await _publish_image(
            self._call, user_id, token, caption, image_url, self.poll_interval
        )


def _first(payload: dict) -> dict:
    """Certaines réponses d'Instagram sont enveloppées dans {"data": [ … ]}."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0]
    return payload
