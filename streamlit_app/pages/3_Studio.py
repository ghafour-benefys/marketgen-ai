"""Studio : un brief à gauche, les variantes générées par plateforme à droite."""

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell
from ui.constants import (
    BRAND_TONE_TO_BRIEF_TONE,
    BRIEF_OBJECTIVES,
    BRIEF_TONES,
    CONTENT_TYPES,
    LANGUAGES,
    PLATFORMS,
    parse_brand_brief,
    platform_label,
)
from ui.content_view import variant_card

ctx = shell.setup_page("Studio")

ui.page_header(
    "Studio",
    "Décrivez votre besoin : trois variantes par plateforme, prêtes à publier.",
    icon_name="magic",
)

brand = ctx.active_brand
if brand is None:
    if ui.empty_state(
        "🏷️",
        "Commencez par créer une marque",
        "Le Studio s'appuie sur l'identité, le public et le ton de votre marque pour rédiger.",
        "Créer une marque",
        key="studio",
    ):
        st.session_state["brands_view"] = "create"
        shell.go("Marques")
    st.stop()

# Les résultats affichés appartiennent à la marque active.
results = st.session_state.get("studio_results")
if results and results["brand_id"] != brand["id"]:
    results = st.session_state["studio_results"] = None

products = shell.call(api.list_items, brand["id"], "products", default=[])
audiences = shell.call(api.list_items, brand["id"], "audiences", default=[])
product_names = {item["id"]: item["name"] for item in products}
audience_names = {item["id"]: item["label"] for item in audiences}
# Langues de la marque en premier.
languages = [*brand["languages"], *(code for code in LANGUAGES if code not in brand["languages"])]

form_column, results_column = st.columns([4, 7], gap="large")

with form_column, st.container(key="studio_form"):
    ui.render('<div class="mg-form-title">Votre brief</div>')
    with st.form("studio_brief", border=False):
        product_id = st.selectbox(
            "Produit",
            [None, *product_names],
            format_func=lambda value: product_names.get(value, "Aucun — toute la marque"),
        )
        audience_id = st.selectbox(
            "Audience",
            [None, *audience_names],
            format_func=lambda value: audience_names.get(value, "Aucune — public de la marque"),
        )
        objective = st.selectbox(
            "Objectif", list(BRIEF_OBJECTIVES), format_func=BRIEF_OBJECTIVES.get
        )
        content_type = st.selectbox(
            "Type de contenu", list(CONTENT_TYPES), format_func=CONTENT_TYPES.get
        )
        platforms = st.multiselect(
            "Plateformes", list(PLATFORMS), default=["instagram"], format_func=platform_label
        )
        tone_column, language_column = st.columns(2)
        tones = list(BRIEF_TONES)
        tone = tone_column.selectbox(
            "Ton",
            tones,
            index=tones.index(BRAND_TONE_TO_BRIEF_TONE.get(brand["tone"], "professionnel")),
            format_func=BRIEF_TONES.get,
        )
        language = language_column.selectbox("Langue", languages, format_func=LANGUAGES.get)
        instructions = st.text_area(
            "Instructions (facultatif)",
            height=110,
            max_chars=2000,
            placeholder="Ex. mettre en avant la livraison offerte ce week-end.",
        )
        submitted = st.form_submit_button(
            "Générer", type="primary", icon=":material/auto_awesome:", width="stretch"
        )
    if not parse_brand_brief(brand):
        ui.muted(
            "Conseil : analysez d'abord votre profil dans la page Marques. Le Brand Brief "
            "rend les contenus plus fidèles à votre marque."
        )

with results_column:
    if submitted and not platforms:
        api.show_error("Sélectionnez au moins une plateforme.")
    elif submitted:
        count = len(platforms) * 3
        with st.spinner(f"Rédaction de {count} variantes en cours… (jusqu'à deux minutes)"):
            brief = shell.call(
                api.create_brief,
                brand["id"],
                {
                    "product_id": product_id,
                    "audience_id": audience_id,
                    "objective": objective,
                    "content_type": content_type,
                    "platforms": platforms,
                    "language": language,
                    "tone": tone,
                    "extra_instructions": instructions,
                },
            )
            contents = shell.call(api.generate_brief, brief["id"]) if brief else None
        if contents:
            results = st.session_state["studio_results"] = {
                "brand_id": brand["id"],
                "contents": contents,
            }
            ui.toast_success(f"{len(contents)} variantes générées et enregistrées.")

    if not results:
        ui.empty_state(
            "✨",
            "Vos contenus apparaîtront ici",
            "Remplissez le brief puis cliquez sur « Générer » : pour chaque plateforme, vous "
            "obtiendrez une variante émotionnelle, une informative et une promotionnelle.",
            key="studio_results",
        )
    else:
        contents = results["contents"]
        ordered = list(dict.fromkeys(content["platform"] for content in contents))
        for tab, platform in zip(
            st.tabs([platform_label(p) for p in ordered]), ordered, strict=True
        ):
            with tab:
                for position, content in enumerate(contents):
                    if content["platform"] != platform:
                        continue
                    updated = variant_card(content, scope="studio")
                    if updated:
                        contents[position] = updated
                        st.rerun()
        ui.muted("Ces contenus sont enregistrés : retrouvez-les dans la Bibliothèque.")
