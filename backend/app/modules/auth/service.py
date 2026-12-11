"""Logique d'authentification. Les autres modules n'importent que ce fichier."""

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import DbSession
from app.core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.modules.auth.models import User
from app.modules.auth.schemas import TokenPair, UserRegister


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


def _normalize_email(email: str) -> str:
    return email.strip().lower()


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == _normalize_email(email)))
    return result.scalar_one_or_none()


async def register_user(db: AsyncSession, payload: UserRegister) -> User:
    if await get_user_by_email(db, payload.email) is not None:
        raise EmailAlreadyRegisteredError

    user = User(
        email=_normalize_email(payload.email),
        password_hash=await run_in_threadpool(hash_password, payload.password),
        full_name=payload.full_name,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:  # inscription concurrente avec le même email
        await db.rollback()
        raise EmailAlreadyRegisteredError from exc
    await db.refresh(user)
    return user


async def authenticate(db: AsyncSession, email: str, password: str) -> User:
    user = await get_user_by_email(db, email)
    if user is None:
        raise InvalidCredentialsError
    if not await run_in_threadpool(verify_password, password, user.password_hash):
        raise InvalidCredentialsError
    return user


def issue_tokens(user: User) -> TokenPair:
    subject = str(user.id)
    return TokenPair(
        access_token=create_access_token(subject),
        refresh_token=create_refresh_token(subject),
        expires_in=get_settings().access_token_expire_minutes * 60,
    )


async def _get_user_from_subject(db: AsyncSession, subject: str) -> User | None:
    try:
        user_id = uuid.UUID(subject)
    except ValueError:
        return None
    return await db.get(User, user_id)


async def refresh_tokens(db: AsyncSession, refresh_token: str) -> tuple[User, TokenPair]:
    """Échange un jeton de rafraîchissement valide contre une nouvelle paire."""
    subject = decode_token(refresh_token, "refresh")
    user = await _get_user_from_subject(db, subject)
    if user is None:
        raise TokenError("Jeton invalide.")
    return user, issue_tokens(user)


_bearer = HTTPBearer(auto_error=False, description="Jeton d'accès JWT")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: DbSession,
) -> User:
    if credentials is None:
        raise _unauthorized("Authentification requise.")
    try:
        subject = decode_token(credentials.credentials, "access")
    except TokenError as exc:
        raise _unauthorized(exc.message) from exc

    user = await _get_user_from_subject(db, subject)
    if user is None:
        raise _unauthorized("Jeton invalide.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
