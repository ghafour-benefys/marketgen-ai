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


class SocialStatus(BaseModel):
    configured: bool  # l'application Meta est renseignée dans .env
    connected: bool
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
