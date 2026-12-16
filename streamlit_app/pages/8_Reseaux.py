"""Réseaux : relier la marque à son compte Instagram (connexion directe) et à sa Page
Facebook, pour publier un contenu directement depuis le Studio ou la Bibliothèque."""

from datetime import datetime
from html import escape

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell

ctx = shell.setup_page("Réseaux")
ui.page_header(
    "Réseaux",
    "Connectez-vous avec votre compte Instagram ou Facebook : la marque est reliée et vos "
    "contenus se publient directement.",
    icon_name="share",
)

# --------------------------------------------------------------------------- #
# Retour de la connexion Instagram ou Facebook (?code=…&state=…)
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
    reason = params.get("error_description") or params.get("error_message") or ""
    details = ", ".join(
        f"{key} : {params[key]}"
        for key in ("error", "error_code", "error_reason")
        if params.get(key)
    )
    st.query_params.clear()
    api.show_error(
        f"La connexion a été annulée ou refusée par Meta. {reason} ({details})".strip()
    )
    if "ermission" in reason:
        st.info(
            "Meta refuse les autorisations demandées. Vérifiez dans l'application Meta que "
            "les autorisations de publication (pages_show_list, pages_read_engagement, "
            "pages_manage_posts, instagram_basic, instagram_content_publish) sont ajoutées à "
            "l'application et à sa configuration de connexion, et que vous vous connectez "
            "avec un compte administrateur ou testeur de l'application.",
            icon=":material/help:",
        )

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


def _date(value: str | None) -> str:
    return datetime.fromisoformat(value).strftime("%d/%m/%Y") if value else ""


def _head(network: str, title: str, subtitle: str, state: dict, linked: bool) -> None:
    if state["available"]:
        badge = ui.badge("Prêt à publier", "vert")
    elif linked:
        badge = ui.badge("Relié — publication indisponible", "orange")
    else:
        badge = ui.badge("Non relié", "gris")
    account = ""
    if linked and state.get("account"):
        prefix = "@" if network == "instagram" else ""
        account = f'<div class="mg-social-account">{prefix}{escape(state["account"])}</div>'
    reason = ""
    if linked and not state["available"] and state.get("reason"):
        reason = f'<p class="mg-muted">{escape(state["reason"])}</p>'
    ui.render(
        f"""
        <div class="mg-social-head">
            <span class="mg-social-logo mg-social-{network}">{ui.icon(network)}</span>
            <div><div class="mg-social-title">{title}</div>
            <div class="mg-muted">{subtitle}</div></div>
        </div>
        {badge}{account}{reason}
        """
    )


def _login(network: str, label: str, configured: bool, icon: str = ":material/login:") -> None:
    """Bouton de connexion ; grisé tant que le serveur n'a pas l'application du réseau."""
    url = shell.call(api.social_connect_url, brand["id"], network) if configured else None
    if url:
        st.link_button(label, url, type="primary", icon=icon, width="stretch")
    else:
        st.button(label, disabled=True, icon=icon, width="stretch", key=f"login_off_{network}")
        ui.muted("Connexion pas encore activée sur ce serveur : voir « Activer » plus bas.")


def _unlink(network: str, label: str) -> None:
    if st.button(label, type="tertiary", icon=":material/link_off:", key=f"unlink_{network}"):
        shell.call(api.social_disconnect, brand["id"], network)
        shell.flash("Compte délié.")
        st.rerun()


ui.render(
    f'<p class="mg-social-intro">Comptes reliés à la marque '
    f"<strong>{escape(brand['name'])}</strong></p>"
)
left, right = st.columns(2, gap="medium")

# --------------------------------------------------------------------------- #
# Instagram : connexion directe avec le compte
# --------------------------------------------------------------------------- #
with left, st.container(border=True, key="social_instagram"):
    direct = status["instagram_connected"]
    through_page = not direct and bool(status["instagram"].get("account"))
    _head(
        "instagram",
        "Instagram",
        "Compte professionnel (Business ou Créateur)",
        status["instagram"],
        direct or through_page,
    )
    if direct:
        if status.get("instagram_token_expires_at"):
            ui.muted(
                f"Autorisation valable jusqu'au {_date(status['instagram_token_expires_at'])}, "
                "prolongée automatiquement à chaque publication."
            )
        _login("instagram", "Changer de compte Instagram", True, ":material/sync:")
        _unlink("instagram", "Délier Instagram")
    else:
        if through_page:
            ui.muted("Compte relié par l'intermédiaire de la Page Facebook.")
        else:
            ui.muted(
                "Vous vous identifiez sur instagram.com, vous acceptez la publication, et le "
                "compte est relié à cette marque. MarketGen AI ne voit jamais votre mot de passe."
            )
        _login("instagram", "Se connecter avec Instagram", status["instagram_configured"])

# --------------------------------------------------------------------------- #
# Facebook : connexion, puis choix de la Page
# --------------------------------------------------------------------------- #
with right, st.container(border=True, key="social_facebook"):
    linked = status["facebook_connected"]
    _head("facebook", "Facebook", "Page dont vous êtes administrateur", status["facebook"], linked)
    if linked and status["pages"]:
        options = {page["id"]: page for page in status["pages"]}
        chosen = st.radio(
            "Page à utiliser pour cette marque",
            list(options),
            format_func=lambda page_id: options[page_id]["name"]
            + (
                f" — Instagram @{options[page_id]['instagram_username']}"
                if options[page_id].get("instagram_username")
                else ""
            ),
        )
        if st.button("Utiliser cette Page", type="primary", width="stretch") and shell.call(
            api.social_choose_page, brand["id"], chosen
        ):
            shell.flash("Page enregistrée.")
            st.rerun()
    if linked:
        if status.get("token_expires_at"):
            ui.muted(
                f"Autorisation valable jusqu'au {_date(status['token_expires_at'])} environ ; "
                "reconnectez le compte après cette date."
            )
        _login("facebook", "Reconnecter ou changer de Page", True, ":material/sync:")
        _unlink("facebook", "Délier Facebook")
    else:
        ui.muted(
            "Vous vous identifiez sur facebook.com et vous cochez la Page de cette marque. "
            "Un compte Instagram relié à cette Page est repris automatiquement."
        )
        _login("facebook", "Se connecter avec Facebook", status["facebook_configured"])

if status["connected"]:
    ui.muted(
        "Pour publier : ouvrez un contenu Instagram ou Facebook dans le Studio ou la "
        "Bibliothèque, puis cliquez sur « Publier »."
    )

# --------------------------------------------------------------------------- #
# Activation par l'administrateur du serveur
# --------------------------------------------------------------------------- #
missing = not (status["instagram_configured"] and status["facebook_configured"])
with st.expander("Activer la connexion sur ce serveur (administrateur)", expanded=False):
    ui.render(
        """
        <div class="mg-social-help">
            <p>Instagram et Facebook n'acceptent une connexion que depuis une application
            déclarée chez Meta. C'est une étape unique, faite par l'administrateur ; ensuite
            chaque utilisateur se connecte d'un clic.</p>
            <ol>
                <li>Créer une application sur developers.facebook.com (type « Business »).</li>
                <li><strong>Instagram</strong> : rubrique Instagram → « API setup with Instagram
                login » → « Business login settings ». Y déclarer l'adresse de cette page comme
                adresse de retour, puis copier l'« Instagram App ID » et l'« Instagram app
                secret » dans <code>INSTAGRAM_APP_ID</code>, <code>INSTAGRAM_APP_SECRET</code> et
                <code>INSTAGRAM_REDIRECT_URI</code> du fichier <code>.env</code>.</li>
                <li><strong>Facebook</strong> : ajouter le produit « Facebook Login », déclarer la
                même adresse de retour, puis renseigner <code>META_APP_ID</code>,
                <code>META_APP_SECRET</code> et <code>META_REDIRECT_URI</code>.</li>
                <li>Redémarrer le serveur.</li>
            </ol>
            <p>Instagram télécharge l'image depuis Internet : la publication Instagram exige
            en plus une adresse publique (<code>PUBLIC_API_URL</code>), donc un serveur en
            ligne. Tant que l'application Meta est en mode développement, seuls ses
            administrateurs et testeurs peuvent se connecter.</p>
        </div>
        """
    )
if missing and not status["connected"]:
    st.info(
        "Les boutons grisés attendent l'activation ci-dessus. Aucun identifiant Instagram ou "
        "Facebook n'est jamais saisi dans MarketGen AI.",
        icon=":material/info:",
    )
