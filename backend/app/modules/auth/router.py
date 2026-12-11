from fastapi import APIRouter, HTTPException, status

from app.core.database import DbSession
from app.core.security import TokenError
from app.modules.auth import service
from app.modules.auth.schemas import (
    AuthResponse,
    RefreshRequest,
    UserLogin,
    UserRead,
    UserRegister,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_response(user, tokens) -> AuthResponse:
    return AuthResponse(**tokens.model_dump(), user=UserRead.model_validate(user))


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: UserRegister, db: DbSession) -> AuthResponse:
    try:
        user = await service.register_user(db, payload)
    except service.EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un compte existe déjà avec cette adresse e-mail.",
        ) from exc
    return _auth_response(user, service.issue_tokens(user))


@router.post("/login", response_model=AuthResponse)
async def login(payload: UserLogin, db: DbSession) -> AuthResponse:
    try:
        user = await service.authenticate(db, payload.email, payload.password)
    except service.InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Adresse e-mail ou mot de passe incorrect.",
        ) from exc
    return _auth_response(user, service.issue_tokens(user))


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


@router.get("/me", response_model=UserRead)
async def me(user: service.CurrentUser) -> UserRead:
    return UserRead.model_validate(user)
