"""Pages légales, accessibles sans connexion : mentions légales, confidentialité, CGU, contact."""

import streamlit as st

import api_client as api
from ui import components as ui
from ui import legal
from ui.theme import apply_theme

apply_theme("Informations légales", sidebar=False)

with st.container(key="legal_page"):
    back_page, back_label = (
        ("Home.py", "Retour à l'application")
        if api.is_authenticated() and api.is_verified()
        else ("pages/1_Connexion.py", "Retour à la connexion")
    )
    st.page_link(back_page, label=back_label, icon=":material/arrow_back:")
    ui.page_header(
        "Informations légales",
        f"Dernière mise à jour : {legal.UPDATED_ON}",
        icon_name="shield-check",
    )

    missing = legal.missing_fields()
    if missing:
        labels = ", ".join(legal.IDENTITY_FIELDS[name].lower() for name in missing)
        st.warning(
            f"Informations à compléter par l'éditeur avant la mise en ligne : {labels}.",
            icon=":material/edit_note:",
        )

    for tab, render in zip(st.tabs(list(legal.SECTIONS)), legal.SECTIONS.values(), strict=True):
        with tab:
            st.markdown(render())
