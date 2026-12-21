"""Passerelle de développement pour un tunnel HTTPS vers le PC de l'utilisateur.

Seuls le retour OAuth et la lecture des images signées sont publics. La session
MarketGen reste sur localhost et l'API interne vérifie la signature des images.
"""

import os
import re
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import RedirectResponse

LOCAL_PAGE = "http://localhost:8501/Reseaux"
SIGNED_TOKEN = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
PRIVATE_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex, nofollow",
}


def _callback(request: Request) -> Response:
    """La page Réseaux locale transmet le code à l'API avec la session de l'utilisateur."""
    params = request.query_params
    if "error" in params:
        # Ni le détail du refus ni les paramètres additionnels ne vont dans la redirection.
        query = {"error": "access_denied"}
    else:
        query = {}
        for name in ("code", "state"):
            values = params.getlist(name)
            if len(values) != 1 or not values[0].strip() or len(values[0]) > 2000:
                return Response(status_code=400, headers=PRIVATE_HEADERS)
            query[name] = values[0]
    return RedirectResponse(
        f"{LOCAL_PAGE}?{urlencode(query)}", status_code=303, headers=PRIVATE_HEADERS
    )


def create_app(*, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    api_url = os.getenv("SOCIAL_INTERNAL_API_URL", "http://127.0.0.1:8000").rstrip("/")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    app.add_api_route("/Reseaux", _callback, methods=["GET"])

    @app.get("/health")
    async def health():
        return {"service": "marketgen-social", "status": "ok"}

    @app.api_route("/api/v1/public/images/{token}.jpg", methods=["GET", "HEAD"])
    async def image(token: str, request: Request) -> Response:
        if len(token) > 2000 or not SIGNED_TOKEN.fullmatch(token):
            return Response(status_code=404, headers=PRIVATE_HEADERS)
        try:
            # L'hôte, le chemin et les en-têtes ne proviennent jamais du navigateur.
            async with httpx.AsyncClient(
                transport=transport,
                timeout=httpx.Timeout(15, connect=3),
                follow_redirects=False,
                trust_env=False,
            ) as client:
                result = await client.get(
                    f"{api_url}/api/v1/public/images/{token}.jpg",
                    headers={"Accept": "image/jpeg"},
                )
        except httpx.TimeoutException:
            return Response(status_code=504, headers=PRIVATE_HEADERS)
        except httpx.HTTPError:
            return Response(status_code=502, headers=PRIVATE_HEADERS)

        if result.status_code in (400, 403, 404, 410):
            return Response(status_code=404, headers=PRIVATE_HEADERS)
        media_type = result.headers.get("content-type", "").split(";")[0].strip().lower()
        if (
            result.status_code != 200
            or media_type != "image/jpeg"
            or not result.content.startswith(b"\xff\xd8\xff")
        ):
            return Response(status_code=502, headers=PRIVATE_HEADERS)
        return Response(
            content=result.content if request.method == "GET" else b"",
            media_type="image/jpeg",
            headers={**PRIVATE_HEADERS, "Content-Length": str(len(result.content))},
        )

    return app


app = create_app()
