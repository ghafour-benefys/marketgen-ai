"""Thème global : configuration de page, polices et feuille de style.

`apply_theme()` doit être le premier appel Streamlit de chaque page.
"""

from pathlib import Path

import streamlit as st

from ui.constants import RTL_LANGUAGES

UI_DIR = Path(__file__).parent
LOGO_PATH = UI_DIR.parent / "assets" / "logo.svg"

FONTS_URL = (
    "https://fonts.googleapis.com/css2"
    "?family=Inter:wght@400;500;600;700"
    "&family=Plus+Jakarta+Sans:wght@600;700;800"
    "&family=Noto+Kufi+Arabic:wght@400;600;700"
    "&display=swap"
)
ICONS_URL = "https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css"

# Écran sans barre latérale (connexion).
NO_SIDEBAR_CSS = """
[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"] { display: none !important; }
"""

# Interface en arabe ou en darija : toute l'application passe de droite à gauche.
RTL_CSS = """
[data-testid="stAppViewContainer"], [data-testid="stSidebar"] { direction: rtl; }
.stApp, .stApp p, .stApp label, .stApp input, .stApp textarea, .stApp button,
[class^="mg-"], [class*=" mg-"] { font-family: "Noto Kufi Arabic", "Inter", sans-serif !important; }
"""


def _stylesheet() -> str:
    return (UI_DIR / "styles.css").read_text(encoding="utf-8")


def is_rtl() -> bool:
    return st.session_state.get("ui_lang", "fr") in RTL_LANGUAGES


def apply_theme(page_title: str = "MarketGen AI", *, sidebar: bool = True) -> None:
    title = "MarketGen AI" if page_title == "MarketGen AI" else f"{page_title} · MarketGen AI"
    st.set_page_config(
        page_title=title,
        page_icon=str(LOGO_PATH),
        layout="wide",
        initial_sidebar_state="auto" if sidebar else "collapsed",
    )
    css = _stylesheet()
    if not sidebar:
        css += NO_SIDEBAR_CSS
    if is_rtl():
        css += RTL_CSS
    st.markdown(
        f"<style>@import url('{FONTS_URL}');@import url('{ICONS_URL}');\n{css}</style>",
        unsafe_allow_html=True,
    )
