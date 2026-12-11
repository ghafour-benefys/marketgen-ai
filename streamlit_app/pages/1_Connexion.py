"""Connexion / inscription : écran en deux panneaux, sans barre latérale."""

from html import escape

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell
from ui.theme import apply_theme

apply_theme("Connexion", sidebar=False)

if api.is_authenticated() and api.is_verified():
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
        if api.is_verified():
            shell.flash("Votre compte est créé. Bienvenue sur MarketGen AI !")
            st.switch_page("Home.py")
        st.rerun()  # l'écran demande maintenant le code reçu par e-mail


def _verification_form() -> None:
    user = st.session_state.get("user") or {}
    ui.render(
        f"""
        <div class="mg-auth-head">
            <div class="mg-auth-title">Vérifiez votre adresse</div>
            <p class="mg-auth-subtitle">Saisissez le code à 6 chiffres envoyé à
            <strong>{escape(user.get("email", ""))}</strong>. Il est valable 30 minutes.</p>
        </div>
        """
    )
    shell.show_flash()
    with st.form("verify_form", border=False):
        code = st.text_input("Code de vérification", max_chars=6, placeholder="123456")
        submitted = st.form_submit_button("Valider mon adresse", type="primary", width="stretch")
    if submitted:
        code = code.strip()
        if len(code) != 6 or not code.isdigit():
            api.show_error("Le code contient 6 chiffres.")
        else:
            try:
                api.verify_email(code)
            except api.ApiError as error:
                if error.session_expired:
                    shell.go_to_login(error.message)
                api.show_error(error)
            else:
                shell.flash("Votre adresse est vérifiée. Bienvenue sur MarketGen AI !")
                st.switch_page("Home.py")

    resend, leave = st.columns(2)
    if resend.button("Renvoyer le code", key="resend_code", width="stretch"):
        try:
            api.resend_verification()
        except api.ApiError as error:
            if error.session_expired:
                shell.go_to_login(error.message)
            api.show_error(error)
        else:
            ui.toast_success("Un nouveau code vient de vous être envoyé.")
    if leave.button("Se déconnecter", key="leave_verification", width="stretch"):
        shell.go_to_login()


with st.container(key="auth_layout"):
    left, right = st.columns([55, 45])
    with left:
        _left_panel()
    with right, st.container(key="auth_card"):
        if api.is_authenticated():
            _verification_form()
            st.stop()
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
