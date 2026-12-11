"""Bibliothèque : contenus générés de la marque active, filtrables, avec leur historique."""

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell
from ui.constants import PLATFORMS, platform_label
from ui.content_view import variant_card

ctx = shell.setup_page("Bibliothèque")

ui.page_header(
    "Bibliothèque",
    "Tous les contenus générés pour votre marque, avec l'historique de leurs versions.",
    icon_name="collection",
)

brand = ctx.active_brand
if brand is None:
    if ui.empty_state(
        "🏷️",
        "Aucune marque pour le moment",
        "Créez une marque, puis générez vos premiers contenus dans le Studio.",
        "Créer une marque",
        key="library_brand",
    ):
        st.session_state["brands_view"] = "create"
        shell.go("Marques")
    st.stop()

with st.container(key="library_filters"):
    platform_column, search_column = st.columns([1, 2])
    platform = platform_column.selectbox(
        "Plateforme",
        [None, *PLATFORMS],
        format_func=lambda value: platform_label(value) if value else "Toutes les plateformes",
    )
    query = search_column.text_input(
        "Recherche",
        placeholder="Un mot de l'accroche, du texte ou de l'appel à l'action",
    )

contents = shell.call(api.list_contents, brand["id"], platform, query, default=[])

if not contents and not platform and not query.strip():
    if ui.empty_state(
        "📚",
        "Votre bibliothèque est vide",
        f"Les contenus générés pour {brand['name']} dans le Studio s'enregistrent ici.",
        "Ouvrir le Studio",
        key="library_empty",
    ):
        shell.go("Studio")
    st.stop()

plural = "s" if len(contents) > 1 else ""
ui.muted(f"{len(contents)} contenu{plural} pour {brand['name']}.")
if not contents:
    ui.empty_state(
        "🔎",
        "Aucun contenu ne correspond",
        "Modifiez la plateforme ou les mots recherchés.",
        key="library_no_match",
    )

with st.container(key="grid_library"):
    for start in range(0, len(contents), 2):
        for column, content in zip(st.columns(2), contents[start : start + 2], strict=False):
            with column:
                if variant_card(content, scope="library", show_platform=True):
                    st.rerun()  # relit la liste avec la nouvelle version
