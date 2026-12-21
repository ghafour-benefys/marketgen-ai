"""Client HTTP du backend MarketGen AI.

Seul point de contact entre l'interface et l'API : il ajoute le jeton d'accès,
le renouvelle quand il a expiré, et traduit toute erreur en `ApiError` portant
un message en français prêt à être affiché.
"""

import contextlib
import json
import os
from typing import Any

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
# Les appels qui sollicitent le modèle sont bornés à 120 s côté API (chaîne de secours
# comprise) : on attend un peu plus.
AI_TIMEOUT = httpx.Timeout(135.0, connect=5.0)
SOCIAL_TIMEOUT = httpx.Timeout(120.0, connect=5.0)

SESSION_KEYS = ("access_token", "refresh_token", "user")
# Cookie qui garde la session ouverte après un rechargement de la page. Il contient le
# jeton de rafraîchissement ; sa durée ne dépasse pas celle du jeton (7 jours par défaut).
SESSION_COOKIE = "mg_session"
SESSION_COOKIE_DAYS = int(os.getenv("SESSION_COOKIE_DAYS", "7"))

MSG_SESSION_EXPIRED = "Votre session a expiré. Veuillez vous reconnecter."
MSG_UNREACHABLE = (
    "Impossible de joindre le serveur MarketGen AI. Vérifiez qu'il est démarré, puis réessayez."
)
MSG_TIMEOUT = "Le serveur met trop de temps à répondre. Réessayez dans un instant."

STATUS_MESSAGES = {
    400: "La demande est invalide.",
    401: MSG_SESSION_EXPIRED,
    403: "Vous n'avez pas les droits nécessaires pour cette action.",
    404: "L'élément demandé est introuvable.",
    409: "Cet élément existe déjà.",
    422: "Certaines informations saisies ne sont pas valides.",
    429: "Trop de demandes. Patientez un instant avant de réessayer.",
}
MSG_SERVER_ERROR = "Le serveur a rencontré une erreur. Réessayez dans un instant."

FIELD_LABELS = {
    "email": "L'adresse e-mail",
    "code": "Le code",
    "password": "Le mot de passe",
    "new_password": "Le nouveau mot de passe",
    "full_name": "Le nom complet",
    "name": "Le nom",
    "sector": "Le secteur",
    "description": "La description",
    "tone": "Le ton",
    "languages": "Les langues",
    "objectives": "Les objectifs",
    "label": "Le nom de l'audience",
    "age_min": "L'âge minimum",
    "age_max": "L'âge maximum",
    "price": "Le prix",
    "benefits": "Les bénéfices",
    "categories": "Les critères à retravailler",
}


class ApiError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code

    @property
    def session_expired(self) -> bool:
        return self.status_code == 401


def show_error(error: "ApiError | str") -> None:
    """Affiche une erreur avec le style d'alerte de l'application."""
    message = error.message if isinstance(error, ApiError) else error
    st.error(message, icon=":material/error:")


# --------------------------------------------------------------------------- #
# Traduction des erreurs
# --------------------------------------------------------------------------- #
def _validation_message(error: dict[str, Any]) -> str:
    location = [part for part in error.get("loc", []) if part != "body"]
    field = next((part for part in reversed(location) if isinstance(part, str)), "")
    subject = FIELD_LABELS.get(field, f"Le champ « {field} »" if field else "La saisie")
    plural = subject.startswith("Les ")
    kind = error.get("type", "")
    context = error.get("ctx") or {}

    if kind == "missing":
        return f"{subject} {'sont' if plural else 'est'} obligatoire{'s' if plural else ''}."
    if kind == "string_too_short" and context.get("min_length") == 1:
        return f"{subject} est obligatoire."
    if kind == "string_too_short":
        return f"{subject} doit contenir au moins {context.get('min_length')} caractères."
    if kind == "string_too_long":
        return f"{subject} ne doit pas dépasser {context.get('max_length')} caractères."
    if kind == "too_short":
        return f"{subject} : sélectionnez au moins {context.get('min_length')} élément."
    if kind in {"greater_than_equal", "greater_than"}:
        return f"{subject} doit être supérieur ou égal à {context.get('ge', context.get('gt'))}."
    if kind in {"less_than_equal", "less_than"}:
        return f"{subject} doit être inférieur ou égal à {context.get('le', context.get('lt'))}."
    if not field:
        # Erreur de cohérence levée par le backend : son message est déjà en français.
        return str(error.get("msg", "")).removeprefix("Value error, ") or STATUS_MESSAGES[422]
    return f"{subject} ne sont pas valides." if plural else f"{subject} n'est pas valide."


def _error_message(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None

    if isinstance(detail, list) and detail:
        messages = dict.fromkeys(_validation_message(item) for item in detail)
        return " ".join(messages)
    if isinstance(detail, str) and detail and response.status_code != 500:
        return detail  # le backend répond déjà en français (y compris 502/503/504 de l'IA)
    if response.status_code >= 500:
        return MSG_SERVER_ERROR
    return STATUS_MESSAGES.get(response.status_code, "Une erreur inattendue est survenue.")


# --------------------------------------------------------------------------- #
# Session
# --------------------------------------------------------------------------- #
def is_authenticated() -> bool:
    return bool(st.session_state.get("access_token"))


def is_verified() -> bool:
    """Faux tant que l'adresse e-mail du compte connecté n'a pas été confirmée."""
    return bool((st.session_state.get("user") or {}).get("email_verified", True))


def _visitor_headers() -> dict[str, str]:
    """Adresse IP du navigateur, transmise à l'API (limites d'inscription et de connexion).

    Derrière le proxy de l'hébergeur, la dernière valeur de X-Forwarded-For est celle
    qu'il a lui-même ajoutée : elle ne peut pas être falsifiée par le visiteur.
    """
    try:
        forwarded = st.context.headers.get("X-Forwarded-For", "")
        ip = forwarded.split(",")[-1].strip() or (st.context.ip_address or "")
    except Exception:  # hors session navigateur (tests, scripts)
        ip = ""
    return {"X-Forwarded-For": ip} if ip else {}


def _store_session(payload: dict[str, Any]) -> None:
    st.session_state["access_token"] = payload["access_token"]
    st.session_state["refresh_token"] = payload["refresh_token"]
    st.session_state["user"] = payload["user"]
    st.session_state.pop("_signed_out", None)


def logout() -> None:
    """Ferme la session : le serveur révoque ses jetons, puis le navigateur les oublie."""
    refresh_token = st.session_state.get("refresh_token")
    if refresh_token:
        # Serveur injoignable : la session locale est fermée quand même.
        with contextlib.suppress(ApiError):
            _send("POST", "/auth/logout", json={"refresh_token": refresh_token})
    for key in SESSION_KEYS:
        st.session_state.pop(key, None)
    # Le cookie lu à l'ouverture de la page reste visible jusqu'au prochain rechargement :
    # ce drapeau empêche de rouvrir la session avec, et demande son effacement.
    st.session_state["_signed_out"] = True


def delete_account(password: str) -> None:
    """Supprime le compte et toutes ses données, puis ferme la session locale."""
    _request("POST", "/auth/delete-account", json={"password": password})
    for key in SESSION_KEYS:
        st.session_state.pop(key, None)
    st.session_state["_signed_out"] = True


def restore_session() -> bool:
    """Rouvre la session à partir du cookie après un rechargement de la page (F5).

    Renvoie True si l'utilisateur est connecté à la sortie.
    """
    if is_authenticated():
        return True
    if st.session_state.get("_signed_out"):
        return False
    try:
        token = st.context.cookies.get(SESSION_COOKIE)
    except Exception:  # hors session navigateur
        token = None
    if not token:
        return False
    st.session_state["refresh_token"] = token
    try:
        restored = _refresh_session()
    except ApiError:
        # Serveur injoignable : on garde le cookie, la session rouvrira au prochain essai.
        st.session_state.pop("refresh_token", None)
        return False
    if not restored:
        logout()  # jeton expiré ou révoqué : le cookie sera effacé
    return restored


def sync_session_cookie() -> None:
    """Écrit (ou efface) le cookie de session dans le navigateur quand l'état a changé.

    À appeler à chaque affichage de page. Le cookie est limité à ce site (SameSite=Strict)
    et marqué Secure en HTTPS.
    """
    if is_authenticated():
        desired = st.session_state.get("refresh_token", "")
    elif st.session_state.get("_signed_out"):
        desired = ""
    else:
        return
    if st.session_state.get("_cookie_value") == desired:
        return
    st.session_state["_cookie_value"] = desired
    max_age = SESSION_COOKIE_DAYS * 86400 if desired else 0
    script = (
        "<script>document.cookie = "
        f"{json.dumps(SESSION_COOKIE)} + '=' + {json.dumps(desired)} + "
        f"'; Path=/; Max-Age={max_age}; SameSite=Strict' + "
        "(window.location.protocol === 'https:' ? '; Secure' : '');</script>"
    )
    with st.container(key="mg_session_sync"):
        st.html(script, unsafe_allow_javascript=True)


# --------------------------------------------------------------------------- #
# Transport
# --------------------------------------------------------------------------- #
@st.cache_resource
def _http() -> httpx.Client:
    return httpx.Client(base_url=f"{API_URL}/api/v1", timeout=TIMEOUT)


def _send(method: str, path: str, **kwargs: Any) -> httpx.Response:
    try:
        return _http().request(method, path, **kwargs)
    except httpx.TimeoutException as exc:
        raise ApiError(MSG_TIMEOUT) from exc
    except httpx.HTTPError as exc:
        raise ApiError(MSG_UNREACHABLE) from exc


def _refresh_session() -> bool:
    """Échange le jeton de rafraîchissement contre une nouvelle paire de jetons."""
    refresh_token = st.session_state.get("refresh_token")
    if not refresh_token:
        return False
    response = _send("POST", "/auth/refresh", json={"refresh_token": refresh_token})
    if not response.is_success:
        return False
    _store_session(response.json())
    return True


def _request(
    method: str,
    path: str,
    *,
    json: Any = None,
    params: dict[str, Any] | None = None,
    auth: bool = True,
    timeout: httpx.Timeout = TIMEOUT,
    headers: dict[str, str] | None = None,
    raw: bool = False,
) -> Any:
    extra_headers = headers or {}

    def send() -> httpx.Response:
        headers = dict(extra_headers)
        if auth:
            headers["Authorization"] = f"Bearer {st.session_state.get('access_token', '')}"
        return _send(method, path, json=json, params=params, headers=headers, timeout=timeout)

    if auth and not is_authenticated():
        raise ApiError(MSG_SESSION_EXPIRED, 401)

    response = send()
    if response.status_code == 401 and auth:
        # Jeton d'accès expiré : on le renouvelle une fois, puis on rejoue la requête.
        if _refresh_session():
            response = send()
        if response.status_code == 401:
            logout()
            raise ApiError(MSG_SESSION_EXPIRED, 401)

    if response.is_success:
        if raw:
            return response.content
        return None if response.status_code == 204 else response.json()
    raise ApiError(_error_message(response), response.status_code)


# --------------------------------------------------------------------------- #
# Authentification
# --------------------------------------------------------------------------- #
def register(email: str, password: str, full_name: str) -> dict[str, Any]:
    payload = _request(
        "POST",
        "/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
        auth=False,
        headers=_visitor_headers(),
    )
    _store_session(payload)
    return payload["user"]


def login(email: str, password: str) -> dict[str, Any]:
    payload = _request(
        "POST",
        "/auth/login",
        json={"email": email, "password": password},
        auth=False,
        headers=_visitor_headers(),
    )
    _store_session(payload)
    return payload["user"]


def verify_email(code: str) -> dict[str, Any]:
    user = _request("POST", "/auth/verify-email", json={"code": code})
    st.session_state["user"] = user
    return user


def resend_verification() -> None:
    _request("POST", "/auth/resend-verification")


def forgot_password(email: str) -> None:
    _request(
        "POST",
        "/auth/forgot-password",
        json={"email": email},
        auth=False,
        headers=_visitor_headers(),
    )


def reset_password(email: str, code: str, new_password: str) -> None:
    _request(
        "POST",
        "/auth/reset-password",
        json={"email": email, "code": code, "new_password": new_password},
        auth=False,
        headers=_visitor_headers(),
    )


def me() -> dict[str, Any]:
    user = _request("GET", "/auth/me")
    st.session_state["user"] = user
    return user


# --------------------------------------------------------------------------- #
# Marques
# --------------------------------------------------------------------------- #
def list_brands() -> list[dict[str, Any]]:
    return _request("GET", "/brands")


def brand_stats() -> dict[str, int]:
    return _request("GET", "/brands/stats")


def create_brand(data: dict[str, Any]) -> dict[str, Any]:
    return _request("POST", "/brands", json=data)


def update_brand(brand_id: str, data: dict[str, Any]) -> dict[str, Any]:
    return _request("PATCH", f"/brands/{brand_id}", json=data)


def delete_brand(brand_id: str) -> None:
    _request("DELETE", f"/brands/{brand_id}")


# --------------------------------------------------------------------------- #
# Audiences et produits (kind = "audiences" ou "products")
# --------------------------------------------------------------------------- #
def list_items(brand_id: str, kind: str) -> list[dict[str, Any]]:
    return _request("GET", f"/brands/{brand_id}/{kind}")


def create_item(brand_id: str, kind: str, data: dict[str, Any]) -> dict[str, Any]:
    return _request("POST", f"/brands/{brand_id}/{kind}", json=data)


def update_item(brand_id: str, kind: str, item_id: str, data: dict[str, Any]) -> dict[str, Any]:
    return _request("PATCH", f"/brands/{brand_id}/{kind}/{item_id}", json=data)


def delete_item(brand_id: str, kind: str, item_id: str) -> None:
    _request("DELETE", f"/brands/{brand_id}/{kind}/{item_id}")


# --------------------------------------------------------------------------- #
# IA : analyse du profil, briefs, génération, bibliothèque
# --------------------------------------------------------------------------- #
def analyze_brand(brand_id: str) -> dict[str, Any]:
    return _request("POST", f"/brands/{brand_id}/analyze", timeout=AI_TIMEOUT)


def create_brief(brand_id: str, data: dict[str, Any]) -> dict[str, Any]:
    return _request("POST", f"/brands/{brand_id}/briefs", json=data)


def generate_brief(brief_id: str) -> list[dict[str, Any]]:
    return _request(
        "POST", f"/briefs/{brief_id}/generate", params={"analyze": "true"}, timeout=AI_TIMEOUT
    )


# --------------------------------------------------------------------------- #
# Calendrier éditorial
# --------------------------------------------------------------------------- #
def list_calendar(brand_id: str, start: str, end: str) -> list[dict[str, Any]]:
    return _request("GET", f"/brands/{brand_id}/calendar", params={"from": start, "to": end})


def plan_content(
    brand_id: str, content_id: str, scheduled_at: str, pillar: str | None = None
) -> dict[str, Any]:
    payload = {"content_id": content_id, "scheduled_at": scheduled_at, "pillar": pillar}
    return _request("POST", f"/brands/{brand_id}/calendar", json=payload)


def update_calendar_entry(entry_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    return _request("PATCH", f"/calendar/{entry_id}", json=changes)


def delete_calendar_entry(entry_id: str) -> None:
    _request("DELETE", f"/calendar/{entry_id}")


# --------------------------------------------------------------------------- #
# Réseaux sociaux : liaison et publication directe
# --------------------------------------------------------------------------- #
def social_status(brand_id: str) -> dict[str, Any]:
    return _request("GET", f"/brands/{brand_id}/social", timeout=SOCIAL_TIMEOUT)


def social_connect_url(brand_id: str, network: str = "facebook") -> str:
    return _request(
        "GET", f"/brands/{brand_id}/social/connect-url", params={"network": network}
    )["url"]


def social_callback(code: str, state: str) -> dict[str, Any]:
    return _request(
        "POST", "/social/callback", json={"code": code, "state": state}, timeout=SOCIAL_TIMEOUT
    )


def social_choose_page(brand_id: str, page_id: str) -> dict[str, Any]:
    return _request(
        "POST", f"/brands/{brand_id}/social/page", json={"page_id": page_id}, timeout=SOCIAL_TIMEOUT
    )


def social_disconnect(brand_id: str, network: str | None = None) -> None:
    params = {"network": network} if network else None
    _request("DELETE", f"/brands/{brand_id}/social", params=params, timeout=SOCIAL_TIMEOUT)


def publish_content(
    content_id: str,
    version_id: str,
    confirm_warnings: bool,
    image_created_at: str | None,
    confirm_outdated_image: bool,
) -> dict[str, Any]:
    return _request(
        "POST",
        f"/contents/{content_id}/publish",
        json={
            "version_id": version_id,
            "confirm_warnings": confirm_warnings,
            "image_created_at": image_created_at,
            "confirm_outdated_image": confirm_outdated_image,
        },
        timeout=AI_TIMEOUT,
    )


def list_publications(content_id: str) -> list[dict[str, Any]]:
    return _request("GET", f"/contents/{content_id}/publications")


def export_content(content_id: str, file_format: str) -> bytes:
    """Un contenu en PDF ou en texte brut."""
    return _request(
        "GET", f"/contents/{content_id}/export", params={"format": file_format}, raw=True
    )


def export_contents(
    brand_id: str, file_format: str, platform: str | None = None, query: str | None = None
) -> bytes:
    """Les contenus d'une marque (ou ceux du filtre) dans un seul fichier."""
    params = {"format": file_format, "platform": platform, "q": (query or "").strip() or None}
    return _request(
        "GET",
        f"/brands/{brand_id}/contents/export",
        params={key: value for key, value in params.items() if value},
        timeout=AI_TIMEOUT,
        raw=True,
    )


def suggest_keywords(content_id: str) -> dict[str, Any]:
    """Mots-clés et hashtags proposés pour la version courante (M4)."""
    return _request("POST", f"/contents/{content_id}/keywords", timeout=AI_TIMEOUT)


def create_content_image(content_id: str, background: str = "auto") -> dict[str, Any]:
    """Crée ou refait le visuel d'un contenu ; renvoie ses dimensions et une note."""
    return _request(
        "POST",
        f"/contents/{content_id}/image",
        json={"background": background},
        timeout=AI_TIMEOUT,
    )


def get_content_image(content_id: str) -> bytes:
    """Octets PNG du visuel (l'API ne le sert qu'au propriétaire du contenu)."""
    return _request("GET", f"/contents/{content_id}/image", raw=True)


def content_image_info(content_id: str) -> dict[str, Any]:
    return _request("GET", f"/contents/{content_id}/image/info")


def list_contents(
    brand_id: str, platform: str | None = None, query: str | None = None
) -> list[dict[str, Any]]:
    params = {"platform": platform, "q": (query or "").strip() or None}
    return _request(
        "GET",
        f"/brands/{brand_id}/contents",
        params={key: value for key, value in params.items() if value},
    )


def list_versions(content_id: str) -> list[dict[str, Any]]:
    return _request("GET", f"/contents/{content_id}/versions")


def analyze_version(version_id: str) -> dict[str, Any]:
    return _request("POST", f"/versions/{version_id}/analyze", timeout=AI_TIMEOUT)


def optimize_version(version_id: str, categories: list[str]) -> dict[str, Any]:
    return _request(
        "POST",
        f"/versions/{version_id}/optimize",
        json={"categories": categories},
        timeout=AI_TIMEOUT,
    )


def regenerate_content(content_id: str) -> dict[str, Any]:
    return _request(
        "POST", f"/contents/{content_id}/regenerate", params={"analyze": "true"}, timeout=AI_TIMEOUT
    )


def update_content(content_id: str, data: dict[str, Any]) -> dict[str, Any]:
    return _request("PATCH", f"/contents/{content_id}", json=data)
