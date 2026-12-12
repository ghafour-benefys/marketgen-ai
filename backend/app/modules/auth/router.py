from fastapi import APIRouter, HTTPException, Request, status

from app.core.config import get_settings
from app.core.database import DbSession
from app.core.mailer import MailerDep, MailerError
from app.core.network import client_ip
from app.core.security import TokenError
from app.modules.auth import service
from app.modules.auth.schemas import (
    AuthResponse,
    DeleteAccountRequest,
    EmailCodeRequest,
    ForgotPasswordRequest,
    RefreshRequest,
    ResetPasswordRequest,
    UserLogin,
    UserRead,
    UserRegister,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_response(user, tokens) -> AuthResponse:
    return AuthResponse(**tokens.model_dump(), user=UserRead.model_validate(user))


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: UserRegister, request: Request, db: DbSession, mailer: MailerDep
) -> AuthResponse:
    try:
        user = await service.register_user(db, payload, ip=client_ip(request))
    except service.EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un compte existe déjà avec cette adresse e-mail.",
        ) from exc
    except service.SignupLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Trop de comptes ont été créés depuis votre connexion aujourd'hui. "
                "Réessayez demain."
            ),
        ) from exc
    if get_settings().email_verification_required:
        try:
            await service.send_email_code(db, user, service.VERIFY, mailer)
        except MailerError:
            # Le compte existe : le code pourra être redemandé depuis l'écran de vérification.
            await db.refresh(user)
    return _auth_response(user, service.issue_tokens(user))


def _code_error(error: service.EmailCodeError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.message)


@router.post("/verify-email", response_model=UserRead)
async def verify_email(
    payload: EmailCodeRequest, user: service.CurrentUser, db: DbSession
) -> UserRead:
    try:
        user = await service.verify_email(db, user, payload.code)
    except service.EmailCodeError as exc:
        raise _code_error(exc) from exc
    return UserRead.model_validate(user)


@router.post("/resend-verification", status_code=status.HTTP_204_NO_CONTENT)
async def resend_verification(user: service.CurrentUser, db: DbSession, mailer: MailerDep) -> None:
    if user.email_verified:
        return
    try:
        await service.send_email_code(db, user, service.VERIFY, mailer)
    except service.EmailCodeError as exc:
        raise _code_error(exc) from exc


@router.post("/login", response_model=AuthResponse)
async def login(payload: UserLogin, request: Request, db: DbSession) -> AuthResponse:
    try:
        user = await service.authenticate(
            db, payload.email, payload.password, ip=client_ip(request)
        )
    except service.TooManyLoginAttemptsError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Trop de tentatives de connexion. "
                f"Réessayez dans {exc.minutes} minutes ou réinitialisez votre mot de passe."
            ),
            headers={"Retry-After": str(exc.minutes * 60)},
        ) from exc
    except service.InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Adresse e-mail ou mot de passe incorrect.",
        ) from exc
    return _auth_response(user, service.issue_tokens(user))


@router.post("/forgot-password", status_code=status.HTTP_204_NO_CONTENT)
async def forgot_password(payload: ForgotPasswordRequest, db: DbSession, mailer: MailerDep) -> None:
    """Toujours 204 : la réponse ne dit pas si un compte existe pour cette adresse."""
    await service.request_password_reset(db, payload.email, mailer)


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(payload: ResetPasswordRequest, db: DbSession) -> None:
    try:
        await service.reset_password(db, payload.email, payload.code, payload.new_password)
    except service.EmailCodeError as exc:
        raise _code_error(exc) from exc


@router.post("/refresh", response_model=AuthResponse)
async def refresh(payload: RefreshRequest, db: DbSession) -> AuthResponse:
    try:
        user, tokens = await service.refresh_tokens(db, payload.refresh_token)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Votre session a expiré. Veuillez vous reconnecter.",
        ) from exc
    return _auth_response(user, tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(payload: RefreshRequest, db: DbSession) -> None:
    """Ferme la session côté serveur : ses jetons sont refusés dès maintenant."""
    await service.revoke_session(db, payload.refresh_token)


@router.post("/delete-account", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    payload: DeleteAccountRequest, user: service.CurrentUser, db: DbSession
) -> None:
    """Supprime le compte et toutes ses données, après confirmation par mot de passe."""
    try:
        await service.delete_account(db, user, payload.password)
    except service.WrongPasswordError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Mot de passe incorrect."
        ) from exc


@router.get("/me", response_model=UserRead)
async def me(user: service.CurrentUser) -> UserRead:
    return UserRead.model_validate(user)
