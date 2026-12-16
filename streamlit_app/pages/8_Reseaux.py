"""Réseaux : relier la marque à une Page Facebook et à son compte Instagram, pour publier
un contenu directement depuis le Studio ou la Bibliothèque."""

from datetime import datetime
from html import escape

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell

ctx = shell.setup_page("Réseaux")
ui.page_header(
    "Réseaux",
    "Reliez votre Page Facebook et votre compte Instagram pour publier vos contenus "
    "directement.",
    icon_name="share",
)

# --------------------------------------------------------------------------- #
# Retour de la connexion Facebook (?code=…&state=…)
# --------------------------------------------------------------------------- #
params = st.query_params
if "code" in params and "state" in params:
    with st.spinner("Finalisation de la connexion…"):
        result = shell.call(api.social_callback, params["code"], params["state"])
    st.query_params.clear()
    if result:
        st.session_state["active_brand_id"] = result["brand_id"]
        shell.flash("Compte relié.")
        st.rerun()
elif "error" in params:
    reason = params.get("error_description") or params.get("error") or ""
    st.query_params.clear()
    api.show_error(f"La connexion à Facebook a été annulée ou refusée. {reason}".strip())

brand = ctx.active_brand
if brand is None:
    if ui.empty_state(
        "🏷️",
        "Aucune marque pour le moment",
        "Créez une marque : chaque marque se relie à sa propre Page.",
        "Créer une marque",
        key="social_brand",
    ):
        st.session_state["brands_view"] = "create"
        shell.go("Marques")
    st.stop()

status = shell.call(api.social_status, brand["id"])
if not status:
    st.stop()

# --------------------------------------------------------------------------- #
# Application Meta absente
# --------------------------------------------------------------------------- #
if not status["configured"]:
    st.info(
        "La publication directe n'est pas encore activée sur ce serveur.",
        icon=":material/info:",
    )
    ui.render(
        """
        <div class="mg-social-help">
            <p><strong>Pour l'activer, l'administrateur doit :</strong></p>
            <ol>
                <li>créer une application sur developers.facebook.com (type « Business ») et y
                ajouter le produit « Facebook Login » ;</li>
                <li>déclarer l'adresse de retour de cette page dans les « URI de redirection
                OAuth valides » de l'application ;</li>
                <li>renseigner <code>META_APP_ID</code>, <code>META_APP_SECRET</code> et
                <code>META_REDIRECT_URI</code> dans <code>.env</code>, puis redémarrer.</li>
            </ol>
            <p>Instagram exige en plus une adresse publique (<code>PUBLIC_API_URL</code>) :
            il télécharge l'image depuis Internet.</p>
        </div>
        """
    )
    st.stop()


def _state_card(title: str, icon_name: str, state: dict) -> str:
    if state["available"]:
        body = f"{ui.badge('Prêt à publier', 'vert')}<div>{escape(state['account'] or '')}</div>"
    else:
        account = f"<div>{escape(state['account'])}</div>" if state.get("account") else ""
        body = (
            f"{ui.badge('Indisponible', 'gris')}{account}"
            f'<p class="mg-muted">{escape(state["reason"] or "")}</p>'
        )
    return (
        f'<div class="mg-social-card"><div class="mg-social-title">{ui.icon(icon_name)} '
        f"{title}</div>{body}</div>"
    )


# --------------------------------------------------------------------------- #
# Compte non relié
# --------------------------------------------------------------------------- #
if not status["connected"]:
    ui.render(
        f"""
        <div class="mg-social-help">
            <p><strong>{escape(brand["name"])}</strong> n'est reliée à aucun compte.</p>
            <ul>
                <li>Vous devez être administrateur de la Page Facebook.</li>
                <li>Pour Instagram, le compte doit être professionnel et relié à cette Page.</li>
                <li>Facebook vous demandera quelles Pages autoriser : cochez celle de cette
                marque.</li>
            </ul>
        </div>
        """
    )
    url = shell.call(api.social_connect_url, brand["id"])
    if url:
        st.link_button(
            "Connecter Facebook et Instagram", url, type="primary", icon=":material/link:"
        )
    st.stop()

# --------------------------------------------------------------------------- #
# Choix de la Page
# --------------------------------------------------------------------------- #
if status["pages"]:
    st.info("Plusieurs Pages sont autorisées : choisissez celle de cette marque.")
    options = {page["id"]: page for page in status["pages"]}
    chosen = st.radio(
        "Page à utiliser",
        list(options),
        format_func=lambda page_id: options[page_id]["name"]
        + (
            f" — Instagram @{options[page_id]['instagram_username']}"
            if options[page_id].get("instagram_username")
            else " — sans compte Instagram relié"
        ),
    )
    if st.button("Utiliser cette Page", type="primary") and shell.call(
        api.social_choose_page, brand["id"], chosen
    ):
        shell.flash("Page enregistrée.")
        st.rerun()

# --------------------------------------------------------------------------- #
# Compte relié
# --------------------------------------------------------------------------- #
ui.render(
    '<div class="mg-social-grid">'
    + _state_card("Facebook", "facebook", status["facebook"])
    + _state_card("Instagram", "instagram", status["instagram"])
    + "</div>"
)
if status.get("token_expires_at"):
    expires = datetime.fromisoformat(status["token_expires_at"])
    ui.muted(
        f"Autorisation valable jusqu'au {expires.strftime('%d/%m/%Y')} environ ; "
        "reconnectez le compte après cette date."
    )
ui.muted(
    "Pour publier : ouvrez un contenu Facebook ou Instagram dans le Studio ou la "
    "Bibliothèque, puis cliquez sur « Publier »."
)

with st.container(key="social_actions", horizontal=True):
    url = shell.call(api.social_connect_url, brand["id"])
    if url:
        st.link_button("Reconnecter ou changer de Page", url, icon=":material/sync:")
    if st.button("Délier le compte", type="tertiary", icon=":material/link_off:"):
        shell.call(api.social_disconnect, brand["id"])
        shell.flash("Compte délié. Les autorisations données à l'application ont été retirées.")
        st.rerun()
