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

if contents:
    with st.expander("Exporter ces contenus (PDF ou texte)", icon=":material/download:"):
        ui.muted(
            "Un seul fichier, rangé par réseau puis par angle, avec les avertissements "
            "« À vérifier avant publication ». Le PDF inclut les images déjà créées."
        )
        # Une optimisation remplace le texte courant sans changer le nombre de contenus.
        version_ids = tuple(item["version"]["id"] for item in contents)
        signature = (brand["id"], platform, query.strip(), version_ids)
        if st.session_state.get("library_export_for") != signature:
            st.session_state.pop("library_export", None)
        if st.button("Préparer l'export", key="library_export_prepare", icon=":material/draft:"):
            with st.spinner("Préparation des fichiers…"):
                files = {
                    file_format: shell.call(
                        lambda fmt=file_format: api.export_contents(
                            brand["id"], fmt, platform, query
                        )
                    )
                    for file_format in ("pdf", "txt")
                }
            if all(files.values()):
                st.session_state["library_export"] = files
                st.session_state["library_export_for"] = signature
        files = st.session_state.get("library_export")
        if files:
            with st.container(key="library_export_files", horizontal=True):
                st.download_button(
                    "Télécharger en PDF", data=files["pdf"], file_name="contenus.pdf",
                    mime="application/pdf", key="library_export_pdf", icon=":material/download:",
                )  # fmt: skip
                st.download_button(
                    "Télécharger en texte (TXT)", data=files["txt"], file_name="contenus.txt",
                    mime="text/plain", key="library_export_txt", icon=":material/download:",
                )  # fmt: skip

with st.container(key="grid_library"):
    for start in range(0, len(contents), 2):
        for column, content in zip(st.columns(2), contents[start : start + 2], strict=False):
            with column:
                updated = variant_card(content, scope="library", show_platform=True)
                if updated:
                    # Garder la version et son score à jour au retour dans le Studio.
                    studio = st.session_state.get("studio_results")
                    if studio and studio["brand_id"] == brand["id"]:
                        for index, item in enumerate(studio["contents"]):
                            if item["id"] == updated["id"]:
                                studio["contents"][index] = updated
                                break
                    st.rerun()  # relit la liste avec la nouvelle version
