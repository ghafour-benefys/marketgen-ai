"""Marques : grille de cartes, assistant de création en 4 étapes, produits et audiences."""

from html import escape
from typing import Any

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell
from ui.constants import (
    DEFAULT_COLORS,
    LANGUAGES,
    OBJECTIVES,
    SECTORS,
    TONES,
    parse_brand_brief,
    split_words,
    tone_label,
)

STEPS = ["Identité", "Public cible", "Objectifs, ton et langues", "Charte"]
COLOR_FIELDS = [
    ("primary", "Couleur primaire"),
    ("secondary", "Couleur secondaire"),
    ("accent", "Couleur d'accent"),
]
ITEM_NAMES = {"products": "le produit", "audiences": "l'audience"}


# --------------------------------------------------------------------------- #
# Assistant de création (état conservé dans st.session_state["wizard"])
# --------------------------------------------------------------------------- #
def _wizard() -> dict[str, Any]:
    if "wizard" not in st.session_state:
        st.session_state["wizard"] = {
            "step": 0,
            "error": None,
            "data": {
                "name": "",
                "sector": SECTORS[0],
                "description": "",
                "aud_label": "",
                "aud_age": (25, 45),
                "aud_interests": "",
                "aud_needs": "",
                "objectives": [],
                "tone": "professionnel",
                "languages": ["fr"],
                "color_primary": DEFAULT_COLORS["primary"],
                "color_secondary": DEFAULT_COLORS["secondary"],
                "color_accent": DEFAULT_COLORS["accent"],
                "words_use": "",
                "words_avoid": "",
            },
        }
    return st.session_state["wizard"]


def _open_wizard() -> None:
    _close_wizard()
    st.session_state["brands_view"] = "create"


def _close_wizard() -> None:
    st.session_state.pop("wizard", None)
    for key in [key for key in st.session_state if str(key).startswith("wz_")]:
        del st.session_state[key]
    st.session_state["brands_view"] = "list"


def _bind(field: str) -> str:
    """Clé du widget d'un champ. Streamlit oublie l'état d'un widget dès qu'il n'est plus
    affiché : on le réamorce donc depuis l'assistant à chaque retour sur l'étape."""
    key = f"wz_{field}"
    if key not in st.session_state:
        st.session_state[key] = _wizard()["data"][field]
    return key


def _sync(*fields: str) -> None:
    data = _wizard()["data"]
    for field in fields:
        data[field] = st.session_state[f"wz_{field}"]


def _step_identity() -> None:
    left, right = st.columns(2)
    with left:
        st.text_input(
            "Nom de la marque *", key=_bind("name"), placeholder="Ex. Atlas Café", max_chars=120
        )
    with right:
        st.selectbox("Secteur d'activité", SECTORS, key=_bind("sector"))
    st.text_area(
        "Description",
        key=_bind("description"),
        height=140,
        placeholder="Que propose votre marque, à qui, et qu'est-ce qui la rend unique ?",
    )
    _sync("name", "sector", "description")


def _step_audience() -> None:
    left, right = st.columns(2)
    with left:
        st.text_input(
            "Nom du public cible *",
            key=_bind("aud_label"),
            placeholder="Ex. Jeunes actifs urbains",
            max_chars=120,
        )
    with right:
        st.slider("Tranche d'âge", 13, 100, key=_bind("aud_age"))
    left, right = st.columns(2)
    with left:
        st.text_input(
            "Centres d'intérêt",
            key=_bind("aud_interests"),
            placeholder="café de spécialité, coworking, voyages",
            help="Séparez les éléments par des virgules.",
        )
    with right:
        st.text_input(
            "Besoins et attentes",
            key=_bind("aud_needs"),
            placeholder="qualité, gain de temps, authenticité",
            help="Séparez les éléments par des virgules.",
        )
    _sync("aud_label", "aud_age", "aud_interests", "aud_needs")

    data = _wizard()["data"]
    interests, needs = split_words(data["aud_interests"]), split_words(data["aud_needs"])
    if interests or needs:
        ui.render(ui.badges(interests, "indigo") + ui.badges(needs, "violet"))


def _step_strategy() -> None:
    data = _wizard()["data"]
    clicked_tone = None
    st.pills(
        "Objectifs marketing *",
        list(OBJECTIVES),
        selection_mode="multi",
        format_func=OBJECTIVES.get,
        key=_bind("objectives"),
    )

    ui.render('<div class="mg-field-label">Ton de la marque *</div>')
    with st.container(key="grid_tones"):
        for column, (value, (label, icon_name, text)) in zip(
            st.columns(4), TONES.items(), strict=True
        ):
            with column:
                selected = data["tone"] == value
                if ui.choice_card(label, text, icon_name, selected=selected, key=value):
                    clicked_tone = value

    st.pills(
        "Langues de publication *",
        list(LANGUAGES),
        selection_mode="multi",
        format_func=LANGUAGES.get,
        key=_bind("languages"),
    )
    _sync("objectives", "languages")

    # On ne relance la page qu'une fois tous les widgets de l'étape affichés : un widget
    # absent d'une exécution perd son état, donc la sélection en cours.
    if clicked_tone:
        data["tone"] = clicked_tone
        st.rerun()


def _step_guidelines() -> None:
    data = _wizard()["data"]
    pickers, preview = st.columns([1, 1])
    with pickers:
        ui.render('<div class="mg-field-label">Couleurs de la marque</div>')
        with st.container(key="color_pickers", horizontal=True):
            for name, label in COLOR_FIELDS:
                st.color_picker(label, key=_bind(f"color_{name}"))
    _sync("color_primary", "color_secondary", "color_accent")
    with preview:
        ui.render('<div class="mg-field-label">Aperçu de la palette</div>')
        ui.palette_preview({name: data[f"color_{name}"] for name, _ in COLOR_FIELDS}, data["name"])

    left, right = st.columns(2)
    with left:
        st.text_input(
            "Mots à utiliser",
            key=_bind("words_use"),
            placeholder="artisanal, local, généreux",
            help="Séparez les mots par des virgules.",
        )
        _sync("words_use")
        ui.render(ui.badges(split_words(data["words_use"]), "vert"))
    with right:
        st.text_input(
            "Mots à éviter",
            key=_bind("words_avoid"),
            placeholder="industriel, pas cher",
            help="Séparez les mots par des virgules.",
        )
        _sync("words_avoid")
        ui.render(ui.badges(split_words(data["words_avoid"]), "rose"))


STEP_RENDERERS = [_step_identity, _step_audience, _step_strategy, _step_guidelines]
STEP_INTROS = [
    ("Identité", "Présentez votre marque en quelques mots."),
    ("Public cible", "À qui s'adressent vos contenus ?"),
    ("Objectifs, ton et langues", "Ce que vous visez, et la voix que vous adoptez."),
    ("Charte", "Les couleurs et le vocabulaire qui vous distinguent."),
]


def _step_error(step: int, data: dict[str, Any]) -> str | None:
    if step == 0 and not data["name"].strip():
        return "Donnez un nom à votre marque pour continuer."
    if step == 1 and not data["aud_label"].strip():
        return "Donnez un nom à votre public cible pour continuer."
    if step == 2:
        if not data["objectives"]:
            return "Sélectionnez au moins un objectif marketing."
        if not data["languages"]:
            return "Sélectionnez au moins une langue de publication."
    return None


def _brand_payload(data: dict[str, Any]) -> dict[str, Any]:
    age_min, age_max = data["aud_age"]
    return {
        "name": data["name"].strip(),
        "sector": data["sector"],
        "description": data["description"].strip(),
        "tone": data["tone"],
        "languages": data["languages"],
        "objectives": data["objectives"],
        "brand_guidelines": {
            "colors": {name: data[f"color_{name}"] for name, _ in COLOR_FIELDS},
            "words_to_use": split_words(data["words_use"]),
            "words_to_avoid": split_words(data["words_avoid"]),
        },
        "audiences": [
            {
                "label": data["aud_label"].strip(),
                "age_min": age_min,
                "age_max": age_max,
                "interests": split_words(data["aud_interests"]),
                "needs": split_words(data["aud_needs"]),
            }
        ],
    }


def render_wizard() -> None:
    wizard = _wizard()
    step, data = wizard["step"], wizard["data"]
    last_step = len(STEPS) - 1

    ui.page_header(
        "Nouvelle marque",
        "Quatre étapes pour décrire votre marque à MarketGen AI.",
        icon_name="building",
        trail=["Marques", "Nouvelle marque"],
    )
    ui.stepper(STEPS, step)

    with st.container(key="wizard_card"):
        title, intro = STEP_INTROS[step]
        ui.render(
            f"""
            <div class="mg-wizard-head">
                <span class="mg-wizard-count">Étape {step + 1} sur {len(STEPS)}</span>
                <div class="mg-card-title">{title}</div>
                <p class="mg-muted">{intro}</p>
            </div>
            """
        )
        STEP_RENDERERS[step]()

        if wizard["error"]:
            api.show_error(wizard["error"])

        with st.container(key="wizard_nav", horizontal=True, horizontal_alignment="right"):
            cancel = st.button("Annuler", key="wz_btn_cancel", type="tertiary")
            previous = st.button(
                "Précédent",
                key="wz_btn_previous",
                icon=":material/arrow_back:",
                disabled=step == 0,
            )
            forward = st.button(
                "Créer la marque" if step == last_step else "Suivant",
                key="wz_btn_next",
                type="primary",
                icon=":material/check:" if step == last_step else ":material/arrow_forward:",
                icon_position="left" if step == last_step else "right",
            )

    if cancel:
        _close_wizard()
        st.rerun()
    if previous:
        wizard["step"], wizard["error"] = step - 1, None
        st.rerun()
    if forward:
        wizard["error"] = _step_error(step, data)
        if wizard["error"] is None and step < last_step:
            wizard["step"] = step + 1
        elif wizard["error"] is None:
            try:
                brand = api.create_brand(_brand_payload(data))
            except api.ApiError as error:
                if error.session_expired:
                    shell.go_to_login(error.message)
                wizard["error"] = error.message
            else:
                st.session_state["active_brand_id"] = brand["id"]
                _close_wizard()
                shell.flash(f"La marque « {brand['name']} » est créée.")
        st.rerun()


# --------------------------------------------------------------------------- #
# Fenêtres de dialogue
# --------------------------------------------------------------------------- #
@st.dialog("Modifier la marque", width="large")
def edit_brand_dialog(brand: dict[str, Any]) -> None:
    guidelines = brand.get("brand_guidelines") or {}
    colors = {**DEFAULT_COLORS, **(guidelines.get("colors") or {})}
    sectors = SECTORS if brand["sector"] in SECTORS else [brand["sector"], *SECTORS]

    with st.form("edit_brand_form", border=False):
        left, right = st.columns(2)
        name = left.text_input("Nom de la marque *", value=brand["name"], max_chars=120)
        sector = right.selectbox(
            "Secteur d'activité", sectors, index=sectors.index(brand["sector"])
        )
        description = st.text_area("Description", value=brand["description"], height=110)
        left, right = st.columns(2)
        tone = left.selectbox(
            "Ton", list(TONES), index=list(TONES).index(brand["tone"]), format_func=tone_label
        )
        languages = right.multiselect(
            "Langues *", list(LANGUAGES), default=brand["languages"], format_func=LANGUAGES.get
        )
        objectives = st.multiselect(
            "Objectifs", list(OBJECTIVES), default=brand["objectives"], format_func=OBJECTIVES.get
        )
        picked = {}
        for column, (color_name, label) in zip(st.columns(3), COLOR_FIELDS, strict=True):
            picked[color_name] = column.color_picker(label, value=colors[color_name])
        left, right = st.columns(2)
        words_use = left.text_input(
            "Mots à utiliser", value=", ".join(guidelines.get("words_to_use", []))
        )
        words_avoid = right.text_input(
            "Mots à éviter", value=", ".join(guidelines.get("words_to_avoid", []))
        )
        submitted = st.form_submit_button("Enregistrer", type="primary", width="stretch")

    if not submitted:
        return
    if not name.strip():
        api.show_error("Le nom de la marque est obligatoire.")
        return
    if not languages:
        api.show_error("Sélectionnez au moins une langue.")
        return
    payload = {
        "name": name.strip(),
        "sector": sector,
        "description": description.strip(),
        "tone": tone,
        "languages": languages,
        "objectives": objectives,
        "brand_guidelines": {
            **guidelines,
            "colors": picked,
            "words_to_use": split_words(words_use),
            "words_to_avoid": split_words(words_avoid),
        },
    }
    if shell.call(api.update_brand, brand["id"], payload):
        shell.flash("La marque a été mise à jour.")
        st.rerun()


@st.dialog("Confirmer la suppression")
def confirm_delete_dialog(target: dict[str, str]) -> None:
    """`target` : kind ("brand", "products" ou "audiences"), brand_id, id et name."""
    kind = target["kind"]
    what = "la marque" if kind == "brand" else ITEM_NAMES[kind]
    consequence = (
        " Ses produits, ses audiences et ses contenus seront supprimés avec elle."
        if kind == "brand"
        else ""
    )
    ui.render(
        f"""
        <p class="mg-dialog-text">Voulez-vous vraiment supprimer {what}
        <strong>« {escape(target["name"])} »</strong>&nbsp;?{consequence}
        Cette action est définitive.</p>
        """
    )
    with st.container(key="danger_confirm", horizontal=True, horizontal_alignment="right"):
        cancel = st.button("Annuler", key="delete_cancel")
        confirm = st.button(
            "Supprimer", key="delete_confirm", type="primary", icon=":material/delete:"
        )
    if cancel:
        st.rerun()
    if not confirm:
        return
    try:
        if kind == "brand":
            api.delete_brand(target["id"])
        else:
            api.delete_item(target["brand_id"], kind, target["id"])
    except api.ApiError as error:
        if error.session_expired:
            shell.go_to_login(error.message)
        api.show_error(error)
        return
    shell.flash(f"« {target['name']} » a été supprimé.")
    st.rerun()


def _save_item(brand_id: str, kind: str, item: dict[str, Any] | None, payload: dict) -> None:
    if item is None:
        saved = shell.call(api.create_item, brand_id, kind, payload)
    else:
        saved = shell.call(api.update_item, brand_id, kind, item["id"], payload)
    if saved:
        shell.flash(f"« {saved.get('name') or saved.get('label')} » est enregistré.")
        st.rerun()


@st.dialog("Produit")
def product_dialog(brand_id: str, product: dict[str, Any] | None = None) -> None:
    product_data = product or {}
    price = product_data.get("price")
    with st.form("product_form", border=False):
        name = st.text_input("Nom du produit *", value=product_data.get("name", ""), max_chars=160)
        description = st.text_area(
            "Description", value=product_data.get("description", ""), height=100
        )
        benefits = st.text_area(
            "Bénéfices clés",
            value="\n".join(product_data.get("benefits", [])),
            height=100,
            help="Un bénéfice par ligne.",
        )
        ingredients = st.text_area(
            "Ingrédients ou composition",
            value="\n".join(product_data.get("ingredients", [])),
            height=80,
            help="Un par ligne. Les textes générés ne citeront aucun autre ingrédient.",
        )
        sales_points = st.text_area(
            "Points de vente",
            value="\n".join(product_data.get("sales_points", [])),
            height=80,
            help="Un par ligne : site, boutique, ville, livraison… Aucun autre lieu ne sera cité.",
        )
        price_value = st.number_input(
            "Prix (facultatif)",
            value=float(price) if price is not None else None,
            min_value=0.0,
            step=1.0,
            format="%.2f",
            placeholder="Laisser vide si non applicable",
        )
        submitted = st.form_submit_button("Enregistrer", type="primary", width="stretch")
    if not submitted:
        return
    if not name.strip():
        api.show_error("Le nom du produit est obligatoire.")
        return
    payload = {
        "name": name.strip(),
        "description": description.strip(),
        "benefits": split_words(benefits),
        "ingredients": split_words(ingredients),
        "sales_points": split_words(sales_points),
        "price": None if price_value is None else f"{price_value:.2f}",
    }
    _save_item(brand_id, "products", product, payload)


@st.dialog("Audience")
def audience_dialog(brand_id: str, audience: dict[str, Any] | None = None) -> None:
    audience_data = audience or {}
    ages = (audience_data.get("age_min", 25), audience_data.get("age_max", 45))
    with st.form("audience_form", border=False):
        label = st.text_input(
            "Nom de l'audience *", value=audience_data.get("label", ""), max_chars=120
        )
        age_min, age_max = st.slider("Tranche d'âge", 13, 100, value=ages)
        interests = st.text_input(
            "Centres d'intérêt",
            value=", ".join(audience_data.get("interests", [])),
            help="Séparez les éléments par des virgules.",
        )
        needs = st.text_input(
            "Besoins et attentes",
            value=", ".join(audience_data.get("needs", [])),
            help="Séparez les éléments par des virgules.",
        )
        submitted = st.form_submit_button("Enregistrer", type="primary", width="stretch")
    if not submitted:
        return
    if not label.strip():
        api.show_error("Le nom de l'audience est obligatoire.")
        return
    payload = {
        "label": label.strip(),
        "age_min": age_min,
        "age_max": age_max,
        "interests": split_words(interests),
        "needs": split_words(needs),
    }
    _save_item(brand_id, "audiences", audience, payload)


# --------------------------------------------------------------------------- #
# Liste des marques
# --------------------------------------------------------------------------- #
def _brand_card(brand: dict[str, Any], *, active: bool) -> None:
    languages = "".join(ui.badge(LANGUAGES.get(code, code), "gris") for code in brand["languages"])
    sector = ui.badge(brand["sector"], "indigo") if brand["sector"] else ""
    active_badge = ui.badge("Active", "vert") if active else ""
    description = brand["description"] or "Aucune description pour le moment."
    with st.container(key=f"brandcard_{brand['id']}"):
        ui.render(
            f"""
            <div class="mg-brand">
                <div class="mg-brand-head">
                    {ui.avatar(brand["name"], 48)}
                    <div class="mg-brand-title">
                        <div class="mg-card-title">{escape(brand["name"])}</div>
                        <div class="mg-badges">{sector}{active_badge}</div>
                    </div>
                </div>
                <p class="mg-brand-description">{escape(description)}</p>
                <div class="mg-badges">
                    {ui.badge(f"Ton {tone_label(brand['tone']).lower()}", "violet")}{languages}
                </div>
            </div>
            """
        )
        with st.container(key=f"brandactions_{brand['id']}", horizontal=True):
            edit = st.button(
                "Modifier", key=f"edit_{brand['id']}", icon=":material/edit:", width="stretch"
            )
            delete = st.button(
                "Supprimer", key=f"delete_{brand['id']}", icon=":material/delete:", width="stretch"
            )
    if edit:
        edit_brand_dialog(brand)
    if delete:
        confirm_delete_dialog(
            {"kind": "brand", "brand_id": brand["id"], "id": brand["id"], "name": brand["name"]}
        )


def _product_html(product: dict[str, Any]) -> str:
    price = ""
    if product.get("price") is not None:
        amount = f"{float(product['price']):,.2f}".replace(",", " ").replace(".", ",")
        price = ui.badge(f"Prix : {amount}", "vert")
    description = (
        f'<p class="mg-mini-text">{escape(product["description"])}</p>'
        if product["description"]
        else ""
    )
    return f"""
        <div class="mg-mini-head">
            <div class="mg-mini-icon mg-tint-violet">{ui.icon("box-seam")}</div>
            <div class="mg-mini-title">{escape(product["name"])}</div>
            {price}
        </div>
        {description}
        {ui.badges(product["benefits"], "gris")}
        {_facts_line("Ingrédients", product.get("ingredients"))}
        {_facts_line("Points de vente", product.get("sales_points"))}
    """


def _facts_line(label: str, values: list[str] | None) -> str:
    text = escape(", ".join(values)) if values else "non renseigné"
    return f'<p class="mg-mini-text"><strong>{label} :</strong> {text}</p>'


def _audience_html(audience: dict[str, Any]) -> str:
    return f"""
        <div class="mg-mini-head">
            <div class="mg-mini-icon mg-tint-indigo">{ui.icon("people")}</div>
            <div class="mg-mini-title">{escape(audience["label"])}</div>
            {ui.badge(f"{audience['age_min']}–{audience['age_max']} ans", "orange")}
        </div>
        {ui.badges(audience["interests"], "indigo")}
        {ui.badges(audience["needs"], "violet")}
    """


def _items_expander(brand_id: str, kind: str, items: list[dict[str, Any]]) -> None:
    is_product = kind == "products"
    title = "Produits" if is_product else "Audiences"
    dialog = product_dialog if is_product else audience_dialog
    to_html = _product_html if is_product else _audience_html
    empty_text = (
        "Aucun produit pour le moment. Ajoutez ceux que vous souhaitez mettre en avant."
        if is_product
        else "Aucune audience pour le moment. Décrivez les publics auxquels vous vous adressez."
    )

    with st.expander(
        f"{title} ({len(items)})",
        expanded=True,
        icon=":material/inventory_2:" if is_product else ":material/groups:",
    ):
        if not items:
            ui.muted(empty_text)
        for start in range(0, len(items), 2):
            for column, item in zip(st.columns(2), items[start : start + 2], strict=False):
                with column, st.container(key=f"mini_{item['id']}"):
                    ui.render(to_html(item))
                    with st.container(key=f"miniactions_{item['id']}", horizontal=True):
                        edit = st.button(
                            "Modifier",
                            key=f"edit_{item['id']}",
                            type="tertiary",
                            icon=":material/edit:",
                        )
                        delete = st.button(
                            "Supprimer",
                            key=f"delete_{item['id']}",
                            type="tertiary",
                            icon=":material/delete:",
                        )
                if edit:
                    dialog(brand_id, item)
                if delete:
                    confirm_delete_dialog(
                        {
                            "kind": kind,
                            "brand_id": brand_id,
                            "id": item["id"],
                            "name": item.get("name") or item.get("label"),
                        }
                    )
        if st.button(
            "Ajouter un produit" if is_product else "Ajouter une audience",
            key=f"add_{kind}",
            icon=":material/add:",
        ):
            dialog(brand_id)


def _brand_brief_section(brand: dict[str, Any]) -> None:
    """M1 — bouton « Analyser mon profil » et affichage du Brand Brief."""
    brief = parse_brand_brief(brand)
    with st.container(key="page_head_brief"):
        title_column, action_column = st.columns([3, 1], vertical_alignment="bottom")
        with title_column:
            ui.section_title(
                "Profil de marque",
                f"Le Brand Brief de {brand['name']} guide la rédaction de tous ses contenus.",
            )
        with action_column:
            analyze = st.button(
                "Relancer l'analyse" if brief else "Analyser mon profil",
                key="analyze_brand",
                type="secondary" if brief else "primary",
                icon=":material/psychology:",
                width="stretch",
            )
    if analyze:
        with st.spinner("Analyse de votre profil de marque en cours…"):
            result = shell.call(api.analyze_brand, brand["id"])
        if result:
            shell.flash("Votre Brand Brief est prêt.")
            st.rerun()

    if not brief:
        ui.muted(
            "Aucune analyse pour le moment. Lancez-la pour obtenir le style de la marque, ses "
            "consignes de ton, son vocabulaire et trois stratégies de contenu."
        )
        return

    with st.container(key="brief_card"):
        ui.render(
            f"""
            <div class="mg-brief-block">
                <div class="mg-brief-label">{ui.icon("stars")} Style de la marque</div>
                <p class="mg-brief-summary">{escape(brief["style_summary"])}</p>
            </div>
            """
        )
        tone_column, vocabulary_column = st.columns(2)
        with tone_column:
            guidelines = "".join(f"<li>{escape(item)}</li>" for item in brief["tone_guidelines"])
            ui.render(
                f"""
                <div class="mg-brief-block">
                    <div class="mg-brief-label">{ui.icon("chat-quote")} Consignes de ton</div>
                    <ul class="mg-brief-list">{guidelines}</ul>
                </div>
                """
            )
        with vocabulary_column:
            ui.render(
                f"""
                <div class="mg-brief-block">
                    <div class="mg-brief-label">{ui.icon("check2-circle")} Mots à utiliser</div>
                    {ui.badges(brief["vocabulary_to_use"], "vert")}
                    <div class="mg-brief-label mg-brief-label-spaced">
                        {ui.icon("slash-circle")} Mots à éviter
                    </div>
                    {ui.badges(brief["vocabulary_to_avoid"], "rose")}
                </div>
                """
            )
    ui.render('<div class="mg-field-label">Stratégies de contenu</div>')
    for index, strategy in enumerate(brief["content_strategies"]):
        with st.expander(strategy["name"], expanded=index == 0, icon=":material/lightbulb:"):
            ui.render(
                f"""
                <p class="mg-muted">{escape(strategy["description"])}</p>
                <div class="mg-brief-label mg-brief-label-spaced">Exemples de sujets</div>
                {ui.badges(strategy["example_topics"], "indigo")}
                """
            )


def render_list(ctx: shell.PageContext) -> None:
    with st.container(key="page_head"):
        title_column, action_column = st.columns([3, 1], vertical_alignment="bottom")
        with title_column:
            ui.page_header(
                "Marques",
                "Vos marques, leur public, leur ton et leur catalogue.",
                icon_name="building",
            )
        with action_column:
            if ctx.brands and st.button(
                "Nouvelle marque",
                key="new_brand",
                type="primary",
                icon=":material/add:",
                width="stretch",
            ):
                _open_wizard()
                st.rerun()

    if not ctx.brands:
        if ui.empty_state(
            "🏷️",
            "Aucune marque pour le moment",
            "Créez votre première marque : identité, public cible, ton et charte, "
            "en quatre étapes guidées.",
            "Créer une marque",
            key="brands",
        ):
            _open_wizard()
            st.rerun()
        return

    active = ctx.active_brand
    with st.container(key="grid_brands"):
        for start in range(0, len(ctx.brands), 3):
            for column, brand in zip(st.columns(3), ctx.brands[start : start + 3], strict=False):
                with column:
                    _brand_card(brand, active=brand["id"] == active["id"])

    _brand_brief_section(active)

    ui.section_title(
        "Produits et audiences",
        f"Catalogue et publics de la marque active : {active['name']}.",
    )
    products = shell.call(api.list_items, active["id"], "products", default=[])
    audiences = shell.call(api.list_items, active["id"], "audiences", default=[])
    with st.container(key="grid_metrics"):
        first, second, third = st.columns(3)
        first.metric("Produits", len(products))
        second.metric("Audiences", len(audiences))
        third.metric("Langues de publication", len(active["languages"]))
    _items_expander(active["id"], "products", products)
    _items_expander(active["id"], "audiences", audiences)


# --------------------------------------------------------------------------- #
# Page
# --------------------------------------------------------------------------- #
context = shell.setup_page("Marques")

if st.session_state.get("brands_view") == "create":
    render_wizard()
else:
    render_list(context)
