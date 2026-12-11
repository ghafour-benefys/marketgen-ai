"""Connexion / inscription : écran en deux panneaux, sans barre latérale."""

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell
from ui.theme import apply_theme

apply_theme("Connexion", sidebar=False)

if api.is_authenticated():
    st.switch_page("Home.py")

HIGHLIGHTS = [
    ("magic", "Générez", "Des contenus fidèles à votre marque, pour chaque réseau social."),
    ("building", "Cadrez", "Un profil de marque analysé par l'IA : ton, vocabulaire, stratégies."),
    (
        "collection",
        "Retrouvez",
        "Une bibliothèque de vos contenus, avec l'historique des versions.",
    ),
]


def _left_panel() -> None:
    highlights = "".join(
        f"""
        <div class="mg-auth-feature">
            <div class="mg-auth-feature-icon">{ui.icon(icon_name)}</div>
            <div>
                <div class="mg-auth-feature-title">{title}</div>
                <div class="mg-auth-feature-text">{text}</div>
            </div>
        </div>
        """
        for icon_name, title, text in HIGHLIGHTS
    )
    ui.render(
        f"""
        <div class="mg-auth-panel">
            <div class="mg-auth-logo">
                <img src="{ui.logo_data_uri()}" alt="">
                <span>MarketGen AI</span>
            </div>
            <div class="mg-auth-main">
                <div class="mg-auth-slogan" role="heading" aria-level="1">
                    Créez, analysez et optimisez votre contenu marketing avec l'IA
                </div>
                <div class="mg-auth-features">{highlights}</div>
            </div>
            <div class="mg-auth-foot">La plateforme de contenu des équipes marketing.</div>
        </div>
        """
    )


def _login_form() -> None:
    with st.form("login_form", border=False):
        email = st.text_input("Adresse e-mail", placeholder="vous@entreprise.com")
        password = st.text_input("Mot de passe", type="password", placeholder="Votre mot de passe")
        submitted = st.form_submit_button("Se connecter", type="primary", width="stretch")
    if not submitted:
        return
    if not email.strip() or not password:
        api.show_error("Saisissez votre adresse e-mail et votre mot de passe.")
        return
    try:
        user = api.login(email.strip(), password)
    except api.ApiError as error:
        api.show_error(error)
        return
    shell.flash(f"Heureux de vous revoir, {user['full_name'].split()[0]} !")
    st.switch_page("Home.py")


def _register_form() -> None:
    with st.form("register_form", border=False):
        full_name = st.text_input("Nom complet", placeholder="Prénom Nom")
        email = st.text_input("Adresse e-mail", placeholder="vous@entreprise.com")
        password = st.text_input(
            "Mot de passe", type="password", placeholder="8 caractères minimum"
        )
        confirmation = st.text_input(
            "Confirmez le mot de passe", type="password", placeholder="Saisissez-le à nouveau"
        )
        submitted = st.form_submit_button("Créer mon compte", type="primary", width="stretch")
    if not submitted:
        return

    if not full_name.strip() or not email.strip() or not password:
        api.show_error("Renseignez votre nom, votre adresse e-mail et un mot de passe.")
    elif len(password) < 8:
        api.show_error("Le mot de passe doit contenir au moins 8 caractères.")
    elif password != confirmation:
        api.show_error("Les deux mots de passe ne sont pas identiques.")
    else:
        try:
            api.register(email.strip(), password, full_name.strip())
        except api.ApiError as error:
            api.show_error(error)
            return
        shell.flash("Votre compte est créé. Bienvenue sur MarketGen AI !")
        st.switch_page("Home.py")


with st.container(key="auth_layout"):
    left, right = st.columns([55, 45])
    with left:
        _left_panel()
    with right, st.container(key="auth_card"):
        ui.render(
            """
            <div class="mg-auth-head">
                <div class="mg-auth-title">Bienvenue</div>
                <p class="mg-auth-subtitle">Connectez-vous ou créez votre compte en une minute.</p>
            </div>
            """
        )
        shell.show_flash()
        login_tab, register_tab = st.tabs(["Connexion", "Inscription"])
        with login_tab:
            _login_form()
        with register_tab:
            _register_form()
