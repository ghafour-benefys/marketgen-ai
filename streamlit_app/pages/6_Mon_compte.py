"""Mon compte : informations du compte et suppression définitive."""

from html import escape

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell

ctx = shell.setup_page("Mon compte")
user = ctx.user

ui.page_header("Mon compte", "Vos informations et la gestion de votre compte.", icon_name="person")

with st.container(key="brief_card"):
    ui.render(
        f"""
        <div class="mg-form-title">Informations</div>
        <p class="mg-mini-text"><strong>Nom :</strong> {escape(user["full_name"])}</p>
        <p class="mg-mini-text"><strong>Adresse e-mail :</strong> {escape(user["email"])}</p>
        <p class="mg-mini-text"><strong>Marques :</strong> {len(ctx.brands)}</p>
        """
    )


@st.dialog("Supprimer mon compte")
def confirm_account_deletion() -> None:
    ui.render(
        """
        <p class="mg-dialog-text">Cette action est <strong>définitive</strong>. Votre compte,
        vos marques, vos produits, vos audiences et tous vos contenus générés seront
        supprimés immédiatement. Rien ne pourra être récupéré.</p>
        """
    )
    with st.form("delete_account_form", border=False):
        password = st.text_input(
            "Pour confirmer, saisissez votre mot de passe", type="password", max_chars=128
        )
        with st.container(key="danger_confirm", horizontal=True, horizontal_alignment="right"):
            confirm = st.form_submit_button(
                "Supprimer définitivement mon compte", type="primary", icon=":material/delete:"
            )
    if not confirm:
        return
    if not password:
        api.show_error("Saisissez votre mot de passe pour confirmer.")
        return
    try:
        api.delete_account(password)
    except api.ApiError as error:
        api.show_error(error.message)
        return
    shell.flash("Votre compte et toutes vos données ont été supprimés.", "info")
    st.switch_page(shell.LOGIN_PAGE)


with st.container(key="account_danger"):
    ui.render(
        """
        <div class="mg-form-title">Supprimer mon compte</div>
        <p class="mg-mini-text">Supprime définitivement votre compte et toutes ses données :
        marques, produits, audiences, contenus et historique. Votre mot de passe vous sera
        demandé pour confirmer.</p>
        """
    )
    with st.container(key="danger_account"):
        if st.button("Supprimer mon compte", type="primary", icon=":material/delete:"):
            confirm_account_deletion()
