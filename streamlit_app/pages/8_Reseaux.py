"""Réseaux : relier la marque à son compte Instagram (connexion directe) et à sa Page
Facebook, pour publier un contenu directement depuis le Studio ou la Bibliothèque."""

from datetime import datetime
from html import escape
from urllib.parse import urlsplit

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell

ctx = shell.setup_page("Réseaux")
ui.page_header(
    "Réseaux",
    "Reliez une Page Facebook ou un compte Instagram professionnel à votre marque.",
    icon_name="share",
)

# --------------------------------------------------------------------------- #
# Retour de la connexion Instagram ou Facebook (?code=…&state=…)
# --------------------------------------------------------------------------- #
error_fields = ("error", "error_code", "error_reason", "error_description", "error_message")
if any(key in st.query_params for key in ("code", "state", *error_fields)):
    # Les paramètres de retour sont à usage unique. Ne jamais afficher le texte de l'URL.
    code, state = st.query_params.get("code"), st.query_params.get("state")
    refused = any(key in st.query_params for key in error_fields)
    permission_error = any(
        "permission" in st.query_params.get(key, "").lower() for key in error_fields
    )
    error_code = st.query_params.get("error_code", "")
    st.query_params.clear()
    if refused:
        detail = ""
        if error_code.isascii() and error_code.isdigit() and len(error_code) <= 10:
            detail = f" (code {error_code})"
        api.show_error(f"Connexion annulée ou refusée par Meta{detail}. Vous pouvez réessayer.")
        if permission_error:
            st.info(
                "Vérifiez votre rôle dans l’application Meta et les autorisations accordées. "
                "Pour Facebook Login, vérifiez pages_show_list, pages_read_engagement, "
                "pages_manage_posts, instagram_basic et instagram_content_publish. "
                "Avec Facebook Login for Business, vérifiez aussi la configuration de connexion.",
                icon=":material/help:",
            )
    elif not code or not state:
        api.show_error("Retour de connexion incomplet. Relancez la connexion depuis cette page.")
    else:
        with st.spinner("Finalisation de la connexion…"):
            result = shell.call(api.social_callback, code, state)
        if result:
            st.session_state["active_brand_id"] = result["brand_id"]
            if result["status"].get("pages"):
                shell.flash("Choisissez la Page Facebook à relier à cette marque.", "info")
            else:
                shell.flash("Compte relié.")
            st.rerun()

brand = ctx.active_brand
if brand is None:
    if ui.empty_state(
        "🏷️",
        "Aucune marque pour le moment",
        "Créez une marque pour lui associer vos comptes.",
        "Créer une marque",
        key="social_brand",
    ):
        st.session_state["brands_view"] = "create"
        shell.go("Marques")
    st.stop()

with st.container(horizontal=True, vertical_alignment="center"):
    ui.render(
        f'<div class="mg-social-intro">Marque · <strong>{escape(brand["name"])}</strong></div>'
    )
    refresh = st.button(
        "Actualiser",
        icon=":material/refresh:",
        help="Relisez les connexions après avoir terminé l’autorisation dans un autre onglet.",
        key="refresh_social",
    )

# Tout clic relance le script, donc un seul appel suffit aussi pour « Actualiser ».
status = shell.call(api.social_status, brand["id"])
if not status:
    st.stop()
if refresh:
    ui.toast_info("État des connexions actualisé.")
setup = status.get("setup") or {}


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
        if not configured:
            ui.muted("Complétez la configuration Meta ci-dessous pour activer ce bouton.")


def _unlink(network: str, label: str) -> None:
    if st.button(label, type="tertiary", icon=":material/link_off:", key=f"unlink_{network}"):
        # La réponse 204 ne contient aucun objet. Une erreur doit rester visible.
        failed = object()
        result = shell.call(api.social_disconnect, brand["id"], network, default=failed)
        if result is not failed:
            shell.flash("Compte délié.")
            st.rerun()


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
            ui.muted(f"Échéance de l’autorisation · {_date(status['instagram_token_expires_at'])}")
        _login(
            "instagram",
            "Reconnecter ou changer de compte",
            status["instagram_configured"],
            ":material/sync:",
        )
        _unlink("instagram", "Délier Instagram")
    else:
        if through_page:
            ui.muted("Compte associé à la Page Facebook. La connexion directe est facultative.")
        else:
            ui.muted(
                "Connectez-vous directement sur Instagram ou choisissez une Page Facebook "
                "déjà associée au compte professionnel."
            )
        if not through_page or status["instagram_configured"]:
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
            key=f"choose_social_page_{brand['id']}",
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
            ui.muted(f"Échéance de l’autorisation · {_date(status['token_expires_at'])}")
        _login(
            "facebook",
            "Reconnecter ou changer de Page",
            status["facebook_configured"],
            ":material/sync:",
        )
        _unlink("facebook", "Délier Facebook")
    else:
        ui.muted(
            "Vous vous identifiez sur facebook.com et vous cochez la Page de cette marque. "
            "Un compte Instagram relié à cette Page est repris automatiquement."
        )
        _login("facebook", "Se connecter avec Facebook", status["facebook_configured"])

if status["facebook"]["available"] or status["instagram"]["available"]:
    ui.muted(
        "Dans le Studio ou la Bibliothèque, ouvrez un contenu du réseau relié "
        "et cliquez sur « Publier »."
    )


# --------------------------------------------------------------------------- #
# Activation par l'administrateur du serveur
# --------------------------------------------------------------------------- #
def _display_url(value: str | None) -> str | None:
    """Seules les adresses publiques sans identifiants ni paramètres sont copiables."""
    if not value:
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return None
        if parts.username is not None or parts.query or parts.fragment:
            return None
    except ValueError:
        return None
    return value


def _network_setup(network: str, title: str, prefix: str) -> None:
    configured = status[f"{network}_configured"]
    missing = setup.get(f"{network}_missing") or []
    redirect = _display_url(setup.get(f"{network}_redirect_uri"))
    ui.render(f'<div class="mg-social-title">{title}</div>')
    if missing:
        ui.muted("Variables à renseigner dans .env")
        ui.render(ui.badges(missing, "orange"))
    elif configured:
        ui.render(ui.badge("Paramètres renseignés", "vert"))
    else:
        ui.muted("Vérifiez ces variables dans .env")
        ui.render(ui.badges([f"{prefix}_APP_ID", f"{prefix}_APP_SECRET"], "gris"))
    if redirect:
        ui.muted("Adresse de retour à copier dans Meta")
        st.code(redirect, language=None, wrap_lines=True)
    else:
        ui.muted(f"Vérifiez {prefix}_REDIRECT_URI ou utilisez SOCIAL_PUBLIC_URL en local.")


local_mode = setup.get("local_mode", False)
public_url = _display_url(setup.get("public_api_url"))
with st.expander("Configuration Meta", expanded=not status["configured"], icon=":material/tune:"):
    ui.muted(
        "Configurez uniquement les connexions utiles à votre marque. Conservez les secrets "
        "de l’application dans le fichier .env du serveur."
    )
    for warning in setup.get("warnings") or []:
        ui.render(
            f'<div class="mg-variant-warning">{ui.icon("exclamation-triangle")}'
            f"<span>{escape(warning)}</span></div>"
        )

    instagram_setup, facebook_setup = st.columns(2, gap="medium")
    with instagram_setup:
        _network_setup("instagram", "Instagram · connexion directe", "INSTAGRAM")
    with facebook_setup:
        _network_setup("facebook", "Facebook · connexion par Page", "META")

    ui.render('<div class="mg-social-title">Images Instagram</div>')
    if public_url:
        ui.muted("Adresse publique utilisée pour les liens temporaires des images")
        st.code(public_url, language=None, wrap_lines=True)
    else:
        ui.muted(
            "Pour publier une image, Instagram doit pouvoir la télécharger depuis Internet. "
            "Renseignez PUBLIC_API_URL sur le serveur ou SOCIAL_PUBLIC_URL en local."
        )
    if local_mode or not public_url:
        ui.render(
            """
            <div class="mg-social-help">
                <strong>Depuis un PC local</strong>
                <ol>
                    <li>Ouvrez MarketGen AI sur <code>http://localhost:8501/Reseaux</code>.
                    Démarrez le relais et dirigez le tunnel HTTPS vers son port local
                    <code>8080</code> par défaut.</li>
                    <li>Dans <code>.env</code>, donnez à <code>SOCIAL_PUBLIC_URL</code>
                    l’adresse HTTPS du tunnel sans chemin. Redémarrez l’API, puis cliquez sur
                    « Actualiser ».</li>
                    <li>Vérifiez que l’adresse du tunnel suivie de <code>/health</code>
                    répond. Copiez les adresses de retour affichées ici dans les réglages de
                    votre application Meta.</li>
                </ol>
                Si le tunnel change d’adresse, mettez à jour le fichier et les adresses de
                retour dans Meta.
            </div>
            """
        )
    else:
        ui.muted(
            "Après une modification de .env, redémarrez l’API, actualisez cette page et "
            "vérifiez les adresses de retour déclarées dans Meta."
        )
