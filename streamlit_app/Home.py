"""Accueil : bienvenue, indicateurs clés et démarrage rapide."""

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell

ctx = shell.setup_page("Accueil")

first_name = ctx.user["full_name"].split()[0]
if ui.hero(
    f"Bonjour {first_name} 👋",
    "Votre espace pour créer, analyser et optimiser le contenu marketing de vos marques.",
    "Créer du contenu",
    key="home",
):
    shell.go("Studio")

stats = shell.call(api.brand_stats, default={})
kpis = [
    ("Marques", "brands", "building", "indigo", "configurées"),
    ("Produits", "products", "box-seam", "violet", "au catalogue"),
    ("Contenus générés", "contents", "magic", "rose", "depuis le Studio"),
    ("Publications planifiées", "scheduled_posts", "calendar3", "vert", "au calendrier"),
]
with st.container(key="grid_kpi"):
    for column, (label, field, icon_name, color, hint) in zip(st.columns(4), kpis, strict=True):
        with column:
            ui.kpi_card(label, stats.get(field, "–"), icon_name=icon_name, color=color, hint=hint)

if not ctx.brands and ui.empty_state(
    "🚀",
    "Créez votre première marque",
    "Décrivez votre identité, votre public et votre ton : MarketGen AI s'en servira "
    "pour produire des contenus qui vous ressemblent.",
    "Créer ma première marque",
    key="home",
):
    st.session_state["brands_view"] = "create"
    shell.go("Marques")

ui.section_title("Démarrage rapide", "Les trois étapes pour publier votre premier contenu.")
actions = [
    ("brand", "Configurer ma marque", "Identité, public cible, ton et charte.", "building",
     "indigo", "Marques"),
    ("post", "Générer un post", "Rédigez un contenu adapté à chaque réseau.", "magic",
     "violet", "Studio"),
    ("calendar", "Voir mon calendrier", "Planifiez et suivez vos publications.", "calendar3",
     "rose", None),
]  # fmt: skip
with st.container(key="grid_actions"):
    for column, (key, title, text, icon_name, color, target) in zip(
        st.columns(3), actions, strict=True
    ):
        with column:
            if ui.action_card(title, text, icon_name, color, key):
                if target is None:
                    ui.toast_info("Le calendrier arrivera dans une prochaine phase.")
                else:
                    shell.go(target)
