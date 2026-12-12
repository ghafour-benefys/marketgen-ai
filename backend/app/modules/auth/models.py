import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, created_at_column, uuid_pk
from app.core.db_types import fk


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(30), default="user", server_default="user")
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Adresse IP à l'inscription, pour limiter le nombre de comptes créés par adresse.
    signup_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Les jetons émis avant cette date ne sont plus acceptés (mot de passe réinitialisé).
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = created_at_column()


class LoginAttempt(Base):
    """Échec de connexion, gardé le temps de la fenêtre de limitation."""

    __tablename__ = "login_attempts"

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(320), index=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = created_at_column()


class RevokedSession(Base):
    """Session fermée par une déconnexion : ses jetons sont refusés jusqu'à leur expiration.
    `session_id` est la revendication « sid » des jetons (ou « jti » pour un ancien jeton)."""

    __tablename__ = "revoked_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = created_at_column()


class EmailCode(Base):
    """Code à 6 chiffres envoyé par e-mail (vérification d'adresse, mot de passe oublié).
    Seule son empreinte est stockée."""

    __tablename__ = "email_codes"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    purpose: Mapped[str] = mapped_column(String(20))  # "verify" | "reset"
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created_at_column()
