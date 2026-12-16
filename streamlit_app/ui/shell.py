"""Ossature commune des pages connectées : thème, garde d'authentification,
barre latérale (marque active, navigation, carte utilisateur) et messages flash."""

from collections.abc import Callable
from dataclasses import dataclass
from html import escape
from typing import Any

import streamlit as st
from streamlit_option_menu import option_menu

import api_client as api
from ui import components as ui
from ui.theme import apply_theme

LOGIN_PAGE = "pages/1_Connexion.py"
LEGAL_PAGE = "pages/5_Informations_legales.py"
ACCOUNT_PAGE = "pages/6_Mon_compte.py"

# libellé -> (icône Bootstrap, page).
NAV: dict[str, tuple[str, str]] = {
    "Accueil": ("house", "Home.py"),
    "Marques": ("building", "pages/2_Marques.py"),
    "Studio": ("magic", "pages/3_Studio.py"),
    "Bibliothèque": ("collection", "pages/4_Bibliotheque.py"),
    "Calendrier": ("calendar3", "pages/7_Calendrier.py"),
    "Réseaux": ("share", "pages/8_Reseaux.py"),
}

_NAV_FONT = "Inter, 'Segoe UI', system-ui, -apple-system, sans-serif"
NAV_STYLES = {
    "container": {
        "padding": "0!important",
        "margin": "0",
        "background-color": "#FFFFFF",
        "border-radius": "0",
    },
    "icon": {"font-size": "16px"},
    "nav-link": {
        "font-family": _NAV_FONT,
        "font-size": "14px",
        "font-weight": "500",
        "color": "#475569",
        "padding": "10px 12px",
        "margin": "2px 0",
        "border-radius": "12px",
        "--hover-color": "#F1F5F9",
    },
    "nav-link-selected": {
        "background-color": "#EEF2FF",
        "color": "#6366F1",
        "font-weight": "600",
    },
}


@dataclass
class PageContext:
    user: dict[str, Any]
    brands: list[dict[str, Any]]
    active_brand: dict[str, Any] | None


# --------------------------------------------------------------------------- #
# Navigation et messages
# --------------------------------------------------------------------------- #
def flash(message: str, kind: str = "success") -> None:
    """Message affiché une fois, après le prochain rechargement ou changement de page."""
    st.session_state["_flash"] = (kind, message)


def show_flash() -> None:
    kind, message = st.session_state.pop("_flash", (None, None))
    if not message:
        return
    if kind == "success":
        ui.toast_success(message)
    elif kind == "info":
        ui.toast_info(message)
    else:
        api.show_error(message)


def go(label: str) -> None:
    """Change de page. Le compteur force le menu à se réinitialiser sur la page d'arrivée."""
    st.session_state["_nav_seq"] = st.session_state.get("_nav_seq", 0) + 1
    st.switch_page(NAV[label][1])


def go_to_login(message: str | None = None) -> None:
    api.logout()
    if message:
        flash(message, "error")
    st.switch_page(LOGIN_PAGE)


def call(function: Callable[..., Any], *args: Any, default: Any = None) -> Any:
    """Appelle l'API ; en cas d'échec, affiche l'alerte et renvoie `default`.

    Une session expirée renvoie vers l'écran de connexion.
    """
    try:
        return function(*args)
    except api.ApiError as error:
        if error.session_expired:
            go_to_login(error.message)
        api.show_error(error)
        return default


# --------------------------------------------------------------------------- #
# Barre latérale
# --------------------------------------------------------------------------- #
def _active_brand(brands: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not brands:
        st.session_state.pop("active_brand_id", None)
        return None
    by_id = {brand["id"]: brand for brand in brands}
    active = by_id.get(st.session_state.get("active_brand_id"), brands[0])
    st.session_state["active_brand_id"] = active["id"]
    return active


def _brand_switcher(brands: list[dict[str, Any]], active: dict[str, Any] | None) -> None:
    with st.container(key="sb_brand"):
        if active is None:
            ui.render(
                f"""
                <div class="mg-sb-brand empty">
                    <div class="mg-avatar mg-avatar-empty">{ui.icon("plus-lg")}</div>
                    <div class="mg-sb-brand-text">
                        <span class="mg-sb-caption">Marque active</span>
                        <span class="mg-sb-name">Aucune marque</span>
                    </div>
                </div>
                """
            )
            return

        ui.render(
            f"""
            <div class="mg-sb-brand">
                {ui.avatar(active["name"], 38)}
                <div class="mg-sb-brand-text">
                    <span class="mg-sb-caption">Marque active</span>
                    <span class="mg-sb-name">{escape(active["name"])}</span>
                </div>
            </div>
            """
        )
        names = {brand["id"]: brand["name"] for brand in brands}
        ids = list(names)
        # La clé dépend de la sélection : le widget repart toujours de la marque active.
        chosen = st.selectbox(
            "Changer de marque",
            ids,
            index=ids.index(active["id"]),
            format_func=lambda brand_id: names[brand_id],
            key=f"brand_select_{active['id']}_{len(ids)}",
            label_visibility="collapsed",
        )
        if chosen != active["id"]:
            st.session_state["active_brand_id"] = chosen
            st.rerun()


def _user_card(user: dict[str, Any]) -> None:
    with st.container(key="sb_user"):
        ui.render(
            f"""
            <div class="mg-sb-user">
                {ui.avatar(user["full_name"], 36)}
                <div class="mg-sb-brand-text">
                    <span class="mg-sb-name">{escape(user["full_name"])}</span>
                    <span class="mg-sb-email">{escape(user["email"])}</span>
                </div>
            </div>
            """
        )
        if st.button("Déconnexion", key="logout_button", icon=":material/logout:", width="stretch"):
            go_to_login()


def _sidebar(current: str, user: dict[str, Any], brands: list[dict[str, Any]]):
    active = _active_brand(brands)
    labels = list(NAV)
    with st.sidebar:
        ui.render(
            f"""
            <div class="mg-sb-logo">
                <img src="{ui.logo_data_uri()}" alt="">
                <span class="mg-gradient-text">MarketGen AI</span>
            </div>
            """
        )
        _brand_switcher(brands, active)
        ui.render('<div class="mg-sb-heading">Navigation</div>')
        if current in NAV:
            selected = option_menu(
                None,
                labels,
                icons=[NAV[label][0] for label in labels],
                default_index=labels.index(current),
                key=f"nav_{current}_{st.session_state.get('_nav_seq', 0)}",
                styles=NAV_STYLES,
            )
        else:
            # Page hors menu (Mon compte) : liens simples, aucun élément présélectionné.
            selected = None
            for label in labels:
                st.page_link(NAV[label][1], label=label)
        _user_card(user)
        st.page_link(ACCOUNT_PAGE, label="Mon compte")
        st.page_link(LEGAL_PAGE, label="Informations légales")

    if selected and selected != current:
        go(selected)
    return active


# --------------------------------------------------------------------------- #
# Point d'entrée des pages
# --------------------------------------------------------------------------- #
def setup_page(current: str, title: str | None = None) -> PageContext:
    """À appeler en tête de chaque page connectée."""
    apply_theme(title or current)
    if not api.restore_session():  # session en mémoire, sinon cookie (après un F5)
        st.switch_page(LOGIN_PAGE)
    api.sync_session_cookie()

    user = st.session_state.get("user") or call(api.me)
    if not user:
        st.stop()
    if not api.is_verified():
        st.switch_page(LOGIN_PAGE)  # l'écran de connexion demande le code reçu par e-mail

    brands = call(api.list_brands, default=[])
    active = _sidebar(current, user, brands)
    show_flash()
    return PageContext(user=user, brands=brands, active_brand=active)
