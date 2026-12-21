import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class PageOption(BaseModel):
    id: str
    name: str
    instagram_username: str | None = None


class NetworkState(BaseModel):
    """Peut-on publier sur ce réseau, et sinon pourquoi."""

    available: bool
    account: str | None = None
    reason: str | None = None


class SocialSetup(BaseModel):
    """Diagnostic affichable. Aucun secret ni identifiant d'application."""

    local_mode: bool
    facebook_redirect_uri: str | None
    instagram_redirect_uri: str | None
    public_api_url: str | None
    facebook_missing: list[str]
    instagram_missing: list[str]
    warnings: list[str]


class SocialStatus(BaseModel):
    setup: SocialSetup
    configured: bool  # au moins une des deux connexions est renseignée dans .env
    connected: bool  # au moins un compte est relié
    # Connexion par Facebook (Page, et compte Instagram relié à la Page).
    facebook_configured: bool = False
    facebook_connected: bool = False
    # Connexion directe avec Instagram (sans Page).
    instagram_configured: bool = False
    instagram_connected: bool = False
    instagram_token_expires_at: datetime | None = None
    page_name: str | None = None
    instagram_username: str | None = None
    token_expires_at: datetime | None = None
    # Pages proposées tant qu'aucune n'est choisie.
    pages: list[PageOption] = []
    facebook: NetworkState
    instagram: NetworkState


class ConnectUrl(BaseModel):
    url: str


class CallbackRequest(BaseModel):
    code: str = Field(min_length=1, max_length=2000)
    state: str = Field(min_length=1, max_length=2000)


class CallbackResult(BaseModel):
    brand_id: uuid.UUID
    status: SocialStatus


class PageChoice(BaseModel):
    page_id: str = Field(min_length=1, max_length=64)


class PublishRequest(BaseModel):
    # La version que l'utilisateur a relue au moment de confirmer.
    version_id: uuid.UUID | None = None
    image_created_at: datetime | None = None
    confirm_outdated_image: bool = False
    # Obligatoire quand le texte porte des avertissements « À vérifier avant publication ».
    confirm_warnings: bool = False


class PublicationRead(BaseModel):
    id: uuid.UUID
    content_id: uuid.UUID
    version_id: uuid.UUID | None
    platform: str
    status: str
    external_id: str | None
    permalink: str | None
    error: str | None
    created_at: datetime
