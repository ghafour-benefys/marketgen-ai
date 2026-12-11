"""Logique d'authentification. Les autres modules n'importent que ce fichier."""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import DbSession
from app.core.mailer import Mailer
from app.core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.modules.auth.models import EmailCode, LoginAttempt, User
from app.modules.auth.schemas import TokenPair, UserRegister


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class SignupLimitError(Exception):
    pass


class TooManyLoginAttemptsError(Exception):
    def __init__(self, minutes: int) -> None:
        super().__init__(minutes)
        self.minutes = minutes


class EmailCodeError(Exception):
    """Code refusé (incorrect, expiré, trop d'essais) ou redemandé trop vite."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


VERIFY = "verify"
RESET = "reset"
SIGNUP_WINDOW = timedelta(hours=24)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == _normalize_email(email)))
    return result.scalar_one_or_none()


async def _check_signup_limit(db: AsyncSession, ip: str | None) -> None:
    limit = get_settings().signup_limit_per_ip
    if limit <= 0 or not ip:
        return
    since = datetime.now(UTC) - SIGNUP_WINDOW
    recent = (
        await db.execute(
            select(func.count())
            .select_from(User)
            .where(User.signup_ip == ip, User.created_at >= since)
        )
    ).scalar_one()
    if recent >= limit:
        raise SignupLimitError


async def register_user(db: AsyncSession, payload: UserRegister, ip: str | None = None) -> User:
    if await get_user_by_email(db, payload.email) is not None:
        raise EmailAlreadyRegisteredError
    await _check_signup_limit(db, ip)

    user = User(
        email=_normalize_email(payload.email),
        password_hash=await run_in_threadpool(hash_password, payload.password),
        full_name=payload.full_name,
        # Sans vérification exigée, le compte est utilisable tout de suite.
        email_verified=not get_settings().email_verification_required,
        signup_ip=ip,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:  # inscription concurrente avec le même email
        await db.rollback()
        raise EmailAlreadyRegisteredError from exc
    await db.refresh(user)
    return user


# --------------------------------------------------------------------------- #
# Codes envoyés par e-mail (vérification d'adresse, mot de passe oublié)
# --------------------------------------------------------------------------- #
def _hash_code(user_id: uuid.UUID, purpose: str, code: str) -> str:
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, f"{user_id}:{purpose}:{code}".encode(), hashlib.sha256).hexdigest()


async def _latest_code(db: AsyncSession, user: User, purpose: str) -> EmailCode | None:
    result = await db.execute(
        select(EmailCode)
        .where(
            EmailCode.user_id == user.id,
            EmailCode.purpose == purpose,
            EmailCode.used_at.is_(None),
        )
        .order_by(EmailCode.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


_MAIL_TEXT = {
    VERIFY: (
        "Votre code de vérification MarketGen AI",
        "Bonjour {name},\n\nVotre code de vérification MarketGen AI est : {code}\n\n"
        "Il est valable {minutes} minutes. Si vous n'avez pas créé de compte, ignorez ce message.",
    ),
    RESET: (
        "Réinitialisation de votre mot de passe MarketGen AI",
        "Bonjour {name},\n\nVotre code pour choisir un nouveau mot de passe est : {code}\n\n"
        "Il est valable {minutes} minutes. Si vous n'êtes pas à l'origine de cette demande, "
        "ignorez ce message : votre mot de passe reste inchangé.",
    ),
}


async def send_email_code(db: AsyncSession, user: User, purpose: str, mailer: Mailer) -> None:
    """Crée un code à 6 chiffres (les précédents sont annulés) et l'envoie par e-mail."""
    settings = get_settings()
    now = datetime.now(UTC)
    latest = await _latest_code(db, user, purpose)
    if latest is not None and now - latest.created_at < timedelta(
        seconds=settings.email_code_resend_seconds
    ):
        raise EmailCodeError(
            "Un code vient de vous être envoyé. Patientez une minute avant d'en demander un autre.",
            status_code=429,
        )

    await db.execute(
        update(EmailCode)
        .where(
            EmailCode.user_id == user.id,
            EmailCode.purpose == purpose,
            EmailCode.used_at.is_(None),
        )
        .values(used_at=now)
    )
    code = f"{secrets.randbelow(10**6):06d}"
    db.add(
        EmailCode(
            user_id=user.id,
            purpose=purpose,
            code_hash=_hash_code(user.id, purpose, code),
            expires_at=now + timedelta(minutes=settings.email_code_ttl_minutes),
        )
    )
    subject, body = _MAIL_TEXT[purpose]
    try:
        await mailer.send(
            user.email,
            subject,
            body.format(
                name=user.full_name, code=code, minutes=settings.email_code_ttl_minutes
            ),
        )
    except Exception:
        await db.rollback()  # pas de code en base si l'e-mail n'est pas parti
        raise
    await db.commit()


async def consume_email_code(db: AsyncSession, user: User, purpose: str, code: str) -> None:
    """Valide le code et le rend inutilisable. Lève EmailCodeError sinon."""
    row = await _latest_code(db, user, purpose)
    if row is None or row.expires_at <= datetime.now(UTC):
        raise EmailCodeError("Ce code a expiré. Demandez-en un nouveau.")
    if row.attempts >= get_settings().email_code_max_attempts:
        raise EmailCodeError("Trop d'essais avec ce code. Demandez-en un nouveau.")
    if not hmac.compare_digest(row.code_hash, _hash_code(user.id, purpose, code)):
        row.attempts += 1
        await db.commit()
        raise EmailCodeError("Ce code est incorrect.")
    row.used_at = datetime.now(UTC)
    await db.commit()


async def verify_email(db: AsyncSession, user: User, code: str) -> User:
    if not user.email_verified:
        await consume_email_code(db, user, VERIFY, code)
        user.email_verified = True
        await db.commit()
        await db.refresh(user)
    return user


# --------------------------------------------------------------------------- #
# Connexion, avec limite de tentatives
# --------------------------------------------------------------------------- #
# Empreinte factice : un e-mail inconnu coûte le même temps de calcul qu'un mauvais mot
# de passe, pour ne pas révéler quels comptes existent.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


async def _failed_attempts(db: AsyncSession, since: datetime, *conditions) -> int:
    result = await db.execute(
        select(func.count())
        .select_from(LoginAttempt)
        .where(LoginAttempt.created_at >= since, *conditions)
    )
    return result.scalar_one()


async def _check_login_limit(db: AsyncSession, email: str, ip: str | None) -> None:
    settings = get_settings()
    since = datetime.now(UTC) - timedelta(minutes=settings.login_window_minutes)
    per_pair, per_ip = settings.login_max_attempts, settings.login_max_attempts_per_ip
    pair = [LoginAttempt.email == email]
    pair.append(LoginAttempt.ip == ip if ip else LoginAttempt.ip.is_(None))
    if per_pair > 0 and await _failed_attempts(db, since, *pair) >= per_pair:
        raise TooManyLoginAttemptsError(settings.login_window_minutes)
    # Une même adresse e-mail attaquée depuis de nombreuses adresses IP.
    if per_pair > 0 and await _failed_attempts(db, since, LoginAttempt.email == email) >= (
        per_pair * 4
    ):
        raise TooManyLoginAttemptsError(settings.login_window_minutes)
    if per_ip > 0 and ip and await _failed_attempts(db, since, LoginAttempt.ip == ip) >= per_ip:
        raise TooManyLoginAttemptsError(settings.login_window_minutes)


async def _record_failed_login(db: AsyncSession, email: str, ip: str | None) -> None:
    db.add(LoginAttempt(email=email, ip=ip))
    # Ménage : les échecs de plus d'un jour ne servent plus.
    await db.execute(
        delete(LoginAttempt).where(LoginAttempt.created_at < datetime.now(UTC) - timedelta(days=1))
    )
    await db.commit()


async def authenticate(db: AsyncSession, email: str, password: str, ip: str | None = None) -> User:
    email = _normalize_email(email)
    await _check_login_limit(db, email, ip)

    user = await get_user_by_email(db, email)
    password_hash = user.password_hash if user is not None else _DUMMY_HASH
    valid = await run_in_threadpool(verify_password, password, password_hash)
    if user is None or not valid:
        await _record_failed_login(db, email, ip)
        raise InvalidCredentialsError

    conditions = [LoginAttempt.email == email]
    conditions.append(LoginAttempt.ip == ip if ip else LoginAttempt.ip.is_(None))
    await db.execute(delete(LoginAttempt).where(*conditions))
    await db.commit()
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
