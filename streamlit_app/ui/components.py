"""Composants d'interface réutilisables.

Les composants purement visuels sont du HTML stylé par ui/styles.css. Ceux qui
contiennent une action (hero, état vide, carte cliquable) sont des conteneurs
Streamlit à clé (`st.container(key=...)` -> classe CSS `st-key-...`) habillés par
la feuille de style, avec un vrai `st.button` à l'intérieur.

Tout texte venant de l'utilisateur est échappé avant d'être inséré dans le HTML.
"""

import base64
from collections.abc import Iterable, Sequence
from html import escape

import streamlit as st

from ui.theme import LOGO_PATH, is_rtl

BADGE_COLORS = {"indigo", "violet", "rose", "vert", "orange", "gris"}

_AVATAR_GRADIENTS = [
    ("#6366F1", "#8B5CF6"),
    ("#8B5CF6", "#EC4899"),
    ("#EC4899", "#F59E0B"),
    ("#10B981", "#06B6D4"),
    ("#0EA5E9", "#6366F1"),
    ("#F59E0B", "#EF4444"),
]


# --------------------------------------------------------------------------- #
# Bases
# --------------------------------------------------------------------------- #
def render(markup: str) -> None:
    """Affiche du HTML. Mis sur une ligne pour que Markdown ne l'interprète pas."""
    flat = " ".join(line.strip() for line in markup.splitlines() if line.strip())
    if is_rtl():
        flat = f'<div class="rtl">{flat}</div>'
    st.markdown(flat, unsafe_allow_html=True)


def icon(name: str) -> str:
    return f'<i class="bi bi-{escape(name)}"></i>'


@st.cache_data
def logo_data_uri() -> str:
    encoded = base64.b64encode(LOGO_PATH.read_bytes()).decode()
    return f"data:image/svg+xml;base64,{encoded}"


def initials(name: str) -> str:
    words = [word for word in name.replace("-", " ").split() if word[0].isalnum()]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def avatar(name: str, size: int = 44) -> str:
    """Avatar aux initiales ; la couleur dépend du nom et reste donc stable."""
    start, end = _AVATAR_GRADIENTS[sum(map(ord, name)) % len(_AVATAR_GRADIENTS)]
    style = (
        f"width:{size}px;height:{size}px;font-size:{round(size * 0.38)}px;"
        f"background:linear-gradient(135deg,{start},{end});"
    )
    return f'<div class="mg-avatar" style="{style}">{escape(initials(name))}</div>'


def badge(text: str, color: str = "indigo") -> str:
    color = color if color in BADGE_COLORS else "gris"
    return f'<span class="mg-badge mg-badge-{color}">{escape(text)}</span>'


def badges(texts: Iterable[str], color: str = "indigo") -> str:
    return f'<div class="mg-badges">{"".join(badge(text, color) for text in texts)}</div>'


# --------------------------------------------------------------------------- #
# Structure de page
# --------------------------------------------------------------------------- #
def page_header(
    title: str, subtitle: str = "", icon_name: str = "house", trail: Sequence[str] = ()
) -> None:
    """En-tête de page : fil d'Ariane, icône, titre et sous-titre."""
    crumbs = ["MarketGen AI", *trail] if trail else ["MarketGen AI", title]
    separator = f'<span class="mg-crumb-sep">{icon("chevron-right")}</span>'
    breadcrumb = separator.join(
        f'<span class="mg-crumb{" current" if index == len(crumbs) - 1 else ""}">'
        f"{escape(crumb)}</span>"
        for index, crumb in enumerate(crumbs)
    )
    subtitle_html = f'<p class="mg-page-subtitle">{escape(subtitle)}</p>' if subtitle else ""
    render(
        f"""
        <div class="mg-page-header">
            <nav class="mg-breadcrumb" aria-label="Fil d'Ariane">{breadcrumb}</nav>
            <div class="mg-page-title-row">
                <div class="mg-page-icon">{icon(icon_name)}</div>
                <div>
                    <div class="mg-page-title" role="heading" aria-level="1">{escape(title)}</div>
                    {subtitle_html}
                </div>
            </div>
        </div>
        """
    )


def section_title(title: str, subtitle: str = "") -> None:
    subtitle_html = f'<p class="mg-section-subtitle">{escape(subtitle)}</p>' if subtitle else ""
    render(
        f"""
        <div class="mg-section">
            <div class="mg-section-title" role="heading" aria-level="2">{escape(title)}</div>
            {subtitle_html}
        </div>
        """
    )


def hero(title: str, text: str, button_label: str | None = None, key: str = "main") -> bool:
    """Bandeau d'accueil sur dégradé de marque. Renvoie True si le bouton est cliqué."""
    with st.container(key=f"hero_{key}"):
        render(
            f"""
            <div class="mg-hero-text">
                <div class="mg-hero-title" role="heading" aria-level="1">{escape(title)}</div>
                <p class="mg-hero-body">{escape(text)}</p>
            </div>
            """
        )
        if button_label:
            return st.button(button_label, key=f"btn_hero_{key}", icon=":material/auto_awesome:")
    return False


def kpi_card(
    label: str,
    value: int | str,
    variation: float | None = None,
    icon_name: str = "graph-up",
    color: str = "indigo",
    hint: str = "",
) -> None:
    """Carte KPI. `variation` (en %) s'affiche en vert ou en rouge ; `hint` en gris."""
    detail = ""
    if variation is not None:
        direction = "down" if variation < 0 else "up"
        arrow = icon("arrow-down-right" if variation < 0 else "arrow-up-right")
        detail = f'<span class="mg-kpi-delta {direction}">{arrow} {variation:+.0f} %</span>'
    if hint:
        detail += f'<span class="mg-kpi-hint">{escape(hint)}</span>'
    color = color if color in BADGE_COLORS else "indigo"
    render(
        f"""
        <div class="mg-card mg-kpi">
            <div class="mg-kpi-top">
                <span class="mg-kpi-label">{escape(label)}</span>
                <div class="mg-kpi-icon mg-tint-{color}">{icon(icon_name)}</div>
            </div>
            <div class="mg-kpi-value">{escape(str(value))}</div>
            <div class="mg-kpi-detail">{detail}</div>
        </div>
        """
    )


def card(title: str, content: str, footer: str = "", icon_name: str = "") -> None:
    """Carte générique. `content` et `footer` sont du HTML déjà échappé par l'appelant."""
    icon_html = f'<div class="mg-card-icon">{icon(icon_name)}</div>' if icon_name else ""
    footer_html = f'<div class="mg-card-footer">{footer}</div>' if footer else ""
    render(
        f"""
        <div class="mg-card mg-card-hover">
            <div class="mg-card-head">
                {icon_html}<div class="mg-card-title">{escape(title)}</div>
            </div>
            <div class="mg-card-content">{content}</div>
            {footer_html}
        </div>
        """
    )


def action_card(title: str, text: str, icon_name: str, color: str, key: str) -> bool:
    """Carte entièrement cliquable (un bouton invisible la recouvre)."""
    with st.container(key=f"click_action_{key}"):
        render(
            f"""
            <div class="mg-card mg-action">
                <div class="mg-kpi-icon mg-tint-{color}">{icon(icon_name)}</div>
                <div class="mg-action-body">
                    <div class="mg-card-title">{escape(title)}</div>
                    <p class="mg-action-text">{escape(text)}</p>
                </div>
                <div class="mg-action-arrow">{icon("arrow-right")}</div>
            </div>
            """
        )
        return st.button(title, key=f"action_btn_{key}")


def choice_card(title: str, text: str, icon_name: str, *, selected: bool, key: str) -> bool:
    """Carte sélectionnable (choix unique). Renvoie True si elle vient d'être cliquée."""
    state = " selected" if selected else ""
    check = f'<div class="mg-choice-check">{icon("check-lg")}</div>' if selected else ""
    with st.container(key=f"click_choice_{key}"):
        render(
            f"""
            <div class="mg-card mg-choice{state}">
                {check}
                <div class="mg-choice-icon">{icon(icon_name)}</div>
                <div class="mg-card-title">{escape(title)}</div>
                <p class="mg-action-text">{escape(text)}</p>
            </div>
            """
        )
        return st.button(title, key=f"choice_btn_{key}")


def empty_state(
    illustration: str,
    title: str,
    text: str,
    button_label: str | None = None,
    key: str = "main",
) -> bool:
    """État vide centré. `illustration` : emoji ou balise <svg>."""
    art = illustration if illustration.lstrip().startswith("<svg") else escape(illustration)
    with st.container(key=f"empty_{key}", horizontal_alignment="center"):
        render(
            f"""
            <div class="mg-empty">
                <div class="mg-empty-art">{art}</div>
                <div class="mg-empty-title">{escape(title)}</div>
                <p class="mg-empty-text">{escape(text)}</p>
            </div>
            """
        )
        if button_label:
            return st.button(
                button_label, key=f"btn_empty_{key}", type="primary", icon=":material/add:"
            )
    return False


def stepper(steps: Sequence[str], active: int) -> None:
    """Indicateur d'étapes horizontal ; `active` est l'indice (base 0) de l'étape en cours."""
    parts: list[str] = []
    for index, label in enumerate(steps):
        state = "done" if index < active else "active" if index == active else "todo"
        mark = icon("check-lg") if state == "done" else str(index + 1)
        if index:
            parts.append(f'<div class="mg-step-line{" done" if index <= active else ""}"></div>')
        parts.append(
            f"""
            <div class="mg-step {state}"{' aria-current="step"' if state == "active" else ""}>
                <div class="mg-step-circle">{mark}</div>
                <div class="mg-step-label">{escape(label)}</div>
            </div>
            """
        )
    render(f'<div class="mg-stepper">{"".join(parts)}</div>')


def palette_preview(colors: dict[str, str], brand_name: str = "") -> None:
    """Aperçu d'une palette : pastilles de couleur et aperçu miniature d'une publication."""
    primary, secondary, accent = (
        escape(colors.get(name, "#CBD5E1")) for name in ("primary", "secondary", "accent")
    )
    swatches = "".join(
        f"""
        <div class="mg-swatch">
            <div class="mg-swatch-color" style="background:{value}"></div>
            <div class="mg-swatch-name">{label}</div>
            <div class="mg-swatch-hex">{value.upper()}</div>
        </div>
        """
        for label, value in (("Primaire", primary), ("Secondaire", secondary), ("Accent", accent))
    )
    name = escape(brand_name or "Votre marque")
    render(
        f"""
        <div class="mg-palette">
            <div class="mg-swatches">{swatches}</div>
            <div class="mg-preview">
                <div class="mg-preview-banner"
                     style="background:linear-gradient(135deg,{primary},{secondary})">{name}</div>
                <div class="mg-preview-body">
                    <div class="mg-preview-line" style="width:82%"></div>
                    <div class="mg-preview-line" style="width:58%"></div>
                    <span class="mg-preview-cta" style="background:{accent}">Découvrir</span>
                </div>
            </div>
        </div>
        """
    )


def muted(text: str) -> None:
    render(f'<p class="mg-muted">{escape(text)}</p>')


def toast_success(message: str) -> None:
    st.toast(message, icon=":material/check_circle:")


def toast_info(message: str) -> None:
    st.toast(message, icon=":material/schedule:")
