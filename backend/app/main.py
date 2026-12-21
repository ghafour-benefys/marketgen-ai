from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.ai.errors import AIError
from app.core.config import get_settings
from app.core.database import engine
from app.core.mailer import MailerError
from app.modules.auth.router import router as auth_router
from app.modules.brands.router import router as brands_router
from app.modules.calendar.router import router as calendar_router
from app.modules.content.router import router as content_router
from app.modules.content.service import StaleVersion
from app.modules.social.meta import SocialError
from app.modules.social.router import router as social_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        description=(
            "API de la plateforme MarketGen AI — socle, analyse de marque et génération de contenu."
        ),
        lifespan=lifespan,
        # Documentation interactive et schéma OpenAPI : fermés sauf ENABLE_DOCS=true.
        docs_url="/docs" if settings.enable_docs else None,
        redoc_url="/redoc" if settings.enable_docs else None,
        openapi_url="/openapi.json" if settings.enable_docs else None,
    )
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(brands_router, prefix=settings.api_prefix)
    app.include_router(content_router, prefix=settings.api_prefix)
    app.include_router(calendar_router, prefix=settings.api_prefix)
    app.include_router(social_router, prefix=settings.api_prefix)

    @app.exception_handler(AIError)
    async def ai_error_handler(_: Request, error: AIError) -> JSONResponse:
        """Erreurs de la couche IA (fournisseur, délai, sortie invalide) -> message clair."""
        return JSONResponse(status_code=error.status_code, content={"detail": error.message})

    @app.exception_handler(SocialError)
    async def social_error_handler(_: Request, error: SocialError) -> JSONResponse:
        return JSONResponse(status_code=error.status_code, content={"detail": error.message})

    @app.exception_handler(StaleVersion)
    async def stale_version_handler(_: Request, error: StaleVersion) -> JSONResponse:
        detail = "Le texte ou sa note a changé. Rouvrez le contenu depuis la Bibliothèque."
        return JSONResponse(status_code=409, content={"detail": detail})

    @app.exception_handler(MailerError)
    async def mailer_error_handler(_: Request, error: MailerError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(error)})

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
