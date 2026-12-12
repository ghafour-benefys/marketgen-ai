"""Hachage des mots de passe (argon2) et jetons JWT."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from jose import ExpiredSignatureError, JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings

TokenType = Literal["access", "refresh"]

_pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


class TokenError(Exception):
    """Jeton absent, mal formé, du mauvais type ou expiré."""

    def __init__(self, message: str, *, expired: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.expired = expired


def hash_password(password: str) -> str:
    return _pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _pwd_context.verify(password, password_hash)


def new_session_id() -> str:
    return uuid.uuid4().hex


def create_token(
    subject: str, token_type: TokenType, expires_delta: timedelta, session_id: str | None = None
) -> str:
    """`session_id` (revendication « sid ») est commun aux jetons issus d'une même
    connexion : la déconnexion le révoque, ce qui les invalide tous d'un coup."""
    settings = get_settings()
    now = datetime.now(UTC)
    claims = {
        "sub": subject,
        "type": token_type,
        "sid": session_id or new_session_id(),
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(subject: str, session_id: str | None = None) -> str:
    minutes = get_settings().access_token_expire_minutes
    return create_token(subject, "access", timedelta(minutes=minutes), session_id)


def create_refresh_token(subject: str, session_id: str | None = None) -> str:
    days = get_settings().refresh_token_expire_days
    return create_token(subject, "refresh", timedelta(days=days), session_id)


def decode_token(token: str, expected_type: TokenType) -> str:
    """Valide le jeton et renvoie son sujet (identifiant de l'utilisateur)."""
    return decode_claims(token, expected_type)["sub"]


def decode_claims(token: str, expected_type: TokenType) -> dict:
    """Valide le jeton et renvoie son contenu (`sub`, `iat`, ...)."""
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except ExpiredSignatureError as exc:
        raise TokenError("Jeton expiré.", expired=True) from exc
    except JWTError as exc:
        raise TokenError("Jeton invalide.") from exc

    subject = claims.get("sub")
    if claims.get("type") != expected_type or not subject:
        raise TokenError("Jeton invalide.")
    return claims
