"""Client de l'API Graph de Meta : connexion Facebook, Pages et publication.

Une seule application Meta sert aux deux réseaux : la Page Facebook reçoit la publication
directement ; le compte Instagram professionnel relié à cette Page publie en deux temps
(création d'un conteneur à partir d'une image publique, puis publication).
"""

import asyncio
import logging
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
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
        poll_interval: float = 2.0,
    ) -> None:
        self.app_id = app_id
        self.app_secret = app_secret
        self.redirect_uri = redirect_uri
        self.version = version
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
        if response.status_code >= 400 or (isinstance(payload, dict) and "error" in payload):
            detail = payload.get("error", {}) if isinstance(payload, dict) else {}
            message = detail.get("error_user_msg") or detail.get("message") or "erreur inconnue"
            logger.warning(
                "Meta a refusé %s %s (code %s, type %s) : %s",
                method, path, detail.get("code"), detail.get("type"), str(message)[:300],
            )  # fmt: skip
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
        query = urlencode(
            {
                "client_id": self.app_id,
                "redirect_uri": self.redirect_uri,
                "state": state,
                "scope": ",".join(SCOPES),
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
        for item in payload.get("data", []):
            instagram = item.get("instagram_business_account") or {}
            pages.append(
                Page(
                    id=str(item["id"]),
                    name=item.get("name", ""),
                    access_token=item.get("access_token", ""),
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
        container = await self._call(
            "POST",
            f"/{instagram_id}/media",
            data={"image_url": image_url, "caption": caption, "access_token": page_token},
        )
        container_id = str(container["id"])
        for _ in range(15):  # Meta télécharge l'image avant de rendre le conteneur publiable
            status = await self._call(
                "GET",
                f"/{container_id}",
                params={"fields": "status_code", "access_token": page_token},
            )
            code = status.get("status_code")
            if code in ("FINISHED", "PUBLISHED"):
                break
            if code in ("ERROR", "EXPIRED"):
                raise SocialError("Instagram n'a pas pu préparer l'image de la publication.")
            await asyncio.sleep(self.poll_interval)
        else:
            raise SocialError("Instagram met trop de temps à préparer la publication. Réessayez.")
        media = await self._call(
            "POST",
            f"/{instagram_id}/media_publish",
            data={"creation_id": container_id, "access_token": page_token},
        )
        media_id = str(media["id"])
        permalink = None
        try:
            details = await self._call(
                "GET", f"/{media_id}", params={"fields": "permalink", "access_token": page_token}
            )
            permalink = details.get("permalink")
        except SocialError:  # la publication est faite ; le lien est un confort
            pass
        return Published(media_id, permalink)
