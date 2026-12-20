"""Studio : la section « Générer du contenu », puis les variantes juste en dessous."""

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
from ui.content_view import best_variant_id, variant_card

ctx = shell.setup_page("Studio")

ui.page_header(
    "Studio",
    "Générez vos publications : trois variantes par réseau, avec leurs hashtags.",
    icon_name="magic",
)

brand = ctx.active_brand
if brand is None:
    if ui.empty_state(
        "🏷️",
        "Commencez par créer une marque",
        "Pour générer du contenu, il faut d'abord une marque : son nom, son activité et "
        "son ton. Cela prend deux minutes, puis vous revenez ici.",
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

brand_names = {item["id"]: item["name"] for item in ctx.brands}
products = shell.call(api.list_items, brand["id"], "products", default=[])
audiences = shell.call(api.list_items, brand["id"], "audiences", default=[])
product_names = {item["id"]: item["name"] for item in products}
audience_names = {item["id"]: item["label"] for item in audiences}
# Langues de la marque en premier.
languages = [*brand["languages"], *(code for code in LANGUAGES if code not in brand["languages"])]
tones = list(BRIEF_TONES)
suffix = brand["id"]  # les choix repartent de zéro quand on change de marque

with st.container(key="studio_form"):
    ui.render(
        """
        <div class="mg-generate-head">
            <div class="mg-generate-title">Générer du contenu</div>
            <p class="mg-generate-text">Choisissez un sujet, un réseau, un ton et une langue,
            puis cliquez sur « Générer ». Les textes s'affichent juste en dessous.</p>
        </div>
        """
    )

    brand_column, product_column = st.columns(2)
    chosen_brand = brand_column.selectbox(
        "Marque",
        list(brand_names),
        index=list(brand_names).index(brand["id"]),
        format_func=brand_names.get,
        key=f"studio_brand_{suffix}_{len(brand_names)}",
    )
    if chosen_brand != brand["id"]:
        st.session_state["active_brand_id"] = chosen_brand
        st.rerun()
    product_id = product_column.selectbox(
        "Produit",
        [*product_names, None] if product_names else [None],
        format_func=lambda value: product_names.get(value, "Aucun produit — toute la marque"),
        key=f"studio_product_{suffix}",
        disabled=not product_names,
    )
    if not products:
        with st.container(key="studio_no_product"):
            ui.render(
                f"""
                <div class="mg-variant-warning">{ui.icon("info-circle")}
                <span><strong>Cette marque n'a pas encore de produit.</strong> Vous pouvez
                générer un post sur la marque en général, mais les textes seront plus précis
                avec une fiche produit : bénéfices, ingrédients, points de vente et prix.
                Rien d'autre ne sera affirmé dans les textes.</span></div>
                """
            )
            if st.button("Ajouter un produit", icon=":material/add:", key="studio_add_product"):
                shell.flash(
                    "Ouvrez « Produits et audiences » en bas de la page pour ajouter un produit.",
                    "info",
                )
                shell.go("Marques")

    topic = st.text_input(
        "Sujet du post",
        max_chars=300,
        placeholder="Ex. lancement du sérum, promotion du week-end, conseil beauté du matin",
        key=f"studio_topic_{suffix}",
    )
    platforms = st.pills(
        "Réseau (un ou plusieurs)",
        list(PLATFORMS),
        selection_mode="multi",
        default=["instagram"],
        format_func=platform_label,
        key=f"studio_platforms_{suffix}",
    )
    tone_column, language_column = st.columns(2)
    with tone_column:
        tone = st.pills(
            "Ton",
            tones,
            default=BRAND_TONE_TO_BRIEF_TONE.get(brand["tone"], "professionnel"),
            required=True,
            format_func=BRIEF_TONES.get,
            key=f"studio_tone_{suffix}",
        )
    with language_column:
        language = st.pills(
            "Langue",
            languages,
            default=languages[0],
            required=True,
            format_func=LANGUAGES.get,
            key=f"studio_language_{suffix}",
        )

    with st.expander("Options avancées (facultatif)"):
        audience_column, objective_column, type_column = st.columns(3)
        audience_id = audience_column.selectbox(
            "Audience",
            [None, *audience_names],
            format_func=lambda value: audience_names.get(value, "Aucune — public de la marque"),
            key=f"studio_audience_{suffix}",
        )
        objective = objective_column.selectbox(
            "Objectif",
            list(BRIEF_OBJECTIVES),
            format_func=BRIEF_OBJECTIVES.get,
            key=f"studio_objective_{suffix}",
        )
        content_type = type_column.selectbox(
            "Type de contenu",
            list(CONTENT_TYPES),
            format_func=CONTENT_TYPES.get,
            key=f"studio_type_{suffix}",
        )
        instructions = st.text_area(
            "Consignes supplémentaires",
            height=90,
            max_chars=2000,
            placeholder="Ex. tutoyer, phrase courte, ne pas parler du prix.",
            key=f"studio_instructions_{suffix}",
        )

    with st.container(key="studio_generate"):
        submitted = st.button(
            "Générer", type="primary", icon=":material/auto_awesome:", width="stretch"
        )
    if not parse_brand_brief(brand):
        ui.muted(
            "Conseil : analysez d'abord votre profil dans la page Marques. Le Brand Brief "
            "rend les contenus plus fidèles à votre marque."
        )

if submitted and not platforms:
    api.show_error("Sélectionnez au moins un réseau.")
elif submitted:
    count = len(platforms) * 3
    with st.spinner(f"Rédaction et évaluation de {count} variantes en cours…"):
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
                "topic": topic,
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

ui.render('<div class="mg-results-title" id="resultats">Résultat</div>')
if not results:
    ui.empty_state(
        "✨",
        "Vos contenus apparaîtront ici",
        "Cliquez sur « Générer » : pour chaque réseau, vous obtiendrez une variante "
        "émotionnelle, une informative et une promotionnelle, avec accroche, texte, appel "
        "à l'action et hashtags.",
        key="studio_results",
    )
else:
    contents = results["contents"]
    ordered = list(dict.fromkeys(content["platform"] for content in contents))
    for tab, platform in zip(st.tabs([platform_label(p) for p in ordered]), ordered, strict=True):
        with tab:
            best_id = best_variant_id(contents, platform)
            for position, content in enumerate(contents):
                if content["platform"] != platform:
                    continue
                updated = variant_card(content, scope="studio", best_score=content["id"] == best_id)
                if updated:
                    contents[position] = updated
                    st.rerun()
    with st.container(key="studio_saved", horizontal=True, vertical_alignment="center"):
        ui.muted("Ces contenus sont enregistrés dans la Bibliothèque.")
        if st.button("Ouvrir la Bibliothèque", icon=":material/folder_open:", type="tertiary"):
            shell.go("Bibliothèque")
