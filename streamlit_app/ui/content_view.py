"""Affichage d'un contenu généré : carte d'une variante, avec ses actions
(copier, régénérer, modifier, historique). Partagé par le Studio et la Bibliothèque."""

import hashlib
import json
import os
from datetime import date, datetime, time, timedelta
from html import escape
from typing import Any
from zoneinfo import ZoneInfo

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell
from ui.constants import (
    PILLARS,
    PLATFORMS,
    RTL_LANGUAGES,
    SOURCES,
    VARIANTS,
    platform_label,
    split_words,
)

APP_TIMEZONE = ZoneInfo(os.getenv("APP_TIMEZONE", "Africa/Casablanca"))


def local_datetime(day: date, hour: time) -> str:
    """Date et heure saisies dans le fuseau de l'application, au format ISO."""
    return datetime.combine(day, hour, tzinfo=APP_TIMEZONE).isoformat()


def _multiline(text: str) -> str:
    return escape(text).replace("\n", "<br>")


def _date(value: str) -> str:
    try:
        return datetime.fromisoformat(value).strftime("%d/%m/%Y à %H:%M")
    except ValueError:
        return ""


def _direction(language: str) -> str:
    """Attributs HTML du bloc de texte : droite à gauche pour l'arabe et la darija."""
    return (
        'dir="rtl" class="mg-variant-text mg-rtl-text"'
        if language in RTL_LANGUAGES
        else ('class="mg-variant-text"')
    )


def text_html(version: dict[str, Any], language: str) -> str:
    """Accroche en gras, corps, CTA, hashtags ; objet et aperçu (e-mail) ; scènes (TikTok) ;
    titre d'épingle et mots-clés (Pinterest)."""
    parts = []
    if version.get("pin_title"):
        parts.append(
            '<div class="mg-variant-field"><span>Titre d\'épingle</span>'
            f"{escape(version['pin_title'])}</div>"
        )
    if version.get("email_subject"):
        parts.append(
            '<div class="mg-variant-field"><span>Objet</span>'
            f"{escape(version['email_subject'])}</div>"
        )
    if version.get("email_preview"):
        parts.append(
            '<div class="mg-variant-field"><span>Aperçu</span>'
            f"{escape(version['email_preview'])}</div>"
        )
    parts.append(f'<div class="mg-variant-hook">{escape(version["hook"])}</div>')
    if version.get("video_script"):
        scenes = "".join(f"<li>{escape(scene)}</li>" for scene in version["video_script"])
        parts.append(f'<ol class="mg-scenes">{scenes}</ol>')
    parts.append(f'<div class="mg-variant-body">{_multiline(version["body"])}</div>')
    if version.get("cta"):
        parts.append(
            f'<div class="mg-variant-cta">{ui.icon("cursor")} {escape(version["cta"])}</div>'
        )
    if version.get("hashtags"):
        parts.append(ui.badges([f"#{tag}" for tag in version["hashtags"]], "gris"))
    if version.get("keywords"):
        parts.append(
            '<div class="mg-variant-sublabel">Mots-clés</div>'
            + ui.badges(version["keywords"], "gris")
        )
    return f"<div {_direction(language)}>{''.join(parts)}</div>"


def counter_html(version: dict[str, Any]) -> str:
    """Compteur de caractères : longueur et limite du réseau, calculées par l'API."""
    limit = version.get("char_limit") or 0
    if not limit:
        return ""
    count = version.get("char_count", 0)
    what = "publication entière" if version.get("char_scope") == "post" else "corps du texte"
    state = " over" if count > limit else ""
    return (
        f'<div class="mg-variant-counter{state}">{ui.icon("type")}'
        f"<span>{count:,} / {limit:,} caractères ({what})</span></div>"
    ).replace(",", "\u202f")


def fact_checks_html(version: dict[str, Any]) -> str:
    """Affirmations relevées par l'API et introuvables dans la fiche produit."""
    checks = version.get("fact_checks") or []
    if not checks:
        return ""
    rows = "".join(
        f"<li><strong>{escape(check['label'])} :</strong> "
        + ", ".join(f"« {escape(term)} »" for term in check["terms"])
        + "</li>"
        for check in checks
    )
    return (
        f'<div class="mg-variant-facts">{ui.icon("exclamation-triangle")}<div>'
        "<strong>À vérifier avant publication</strong>"
        "<span>Ces éléments ne figurent pas dans la fiche produit ni dans le profil "
        "de marque. Corrigez le texte ou complétez la fiche.</span>"
        f"<ul>{rows}</ul></div></div>"
    )


def plain_text(content: dict[str, Any]) -> str:
    """Texte prêt à coller dans la plateforme."""
    version = content["version"]
    lines: list[str] = []
    if version.get("email_subject"):
        lines.append(f"Objet : {version['email_subject']}")
    if version.get("email_preview"):
        lines.append(f"Aperçu : {version['email_preview']}")
    if version.get("pin_title"):
        lines.append(f"Titre : {version['pin_title']}")
    if lines:
        lines.append("")
    lines += [version["hook"], ""]
    if version.get("video_script"):
        lines += [*version["video_script"], ""]
    lines.append(version["body"])
    if version.get("cta"):
        lines += ["", version["cta"]]
    if version.get("hashtags"):
        lines += ["", " ".join(f"#{tag}" for tag in version["hashtags"])]
    if version.get("keywords"):
        lines += ["", "Mots-clés : " + ", ".join(version["keywords"])]
    return "\n".join(lines)


def copy_button(text: str, key: str) -> None:
    """Bouton « Copier » : un seul clic place le texte dans le presse-papiers.

    Le bouton est en HTML parce que le presse-papiers n'est accessible que pendant le
    clic de l'utilisateur, ce qu'un aller-retour par le serveur ne permet pas."""
    digest = hashlib.sha1(f"{key}:{text}".encode()).hexdigest()[:12]
    payload = json.dumps(text).replace("</", "<\\/")
    st.html(
        f"""
        <button type="button" class="mg-copy-btn" id="mgcopy-{digest}"
            title="Copier le texte dans le presse-papiers">
            <i class="bi bi-clipboard"></i><span>Copier</span>
        </button>
        <script>
        (() => {{
            const button = document.getElementById("mgcopy-{digest}");
            if (!button || button.dataset.ready) return;
            button.dataset.ready = "1";
            const text = {payload};
            const fallback = () => {{
                const area = document.createElement("textarea");
                area.value = text;
                area.style.position = "fixed";
                area.style.opacity = "0";
                document.body.appendChild(area);
                area.select();
                document.execCommand("copy");
                area.remove();
            }};
            button.addEventListener("click", async () => {{
                try {{ await navigator.clipboard.writeText(text); }} catch (error) {{ fallback(); }}
                const label = button.querySelector("span");
                button.classList.add("done");
                label.textContent = "Copié";
                setTimeout(() => {{
                    button.classList.remove("done");
                    label.textContent = "Copier";
                }}, 1800);
            }});
        }})();
        </script>
        """,
        width="content",
        unsafe_allow_javascript=True,
    )


def _toggle(panel: str, content_id: str) -> None:
    """Ouvre un panneau de la carte (édition, historique) ou le referme."""
    key = f"panel_{content_id}"
    st.session_state[key] = None if st.session_state.get(key) == panel else panel


def _edit_form(content: dict[str, Any]) -> dict[str, Any] | None:
    version, content_id = content["version"], content["id"]
    with st.form(f"edit_form_{content_id}", border=False):
        payload: dict[str, Any] = {}
        if content["platform"] == "email":
            payload["email_subject"] = st.text_input(
                "Objet", value=version.get("email_subject") or "", max_chars=120
            )
            payload["email_preview"] = st.text_input(
                "Texte d'aperçu", value=version.get("email_preview") or ""
            )
        if content["platform"] == "pinterest":
            payload["pin_title"] = st.text_input(
                "Titre d'épingle", value=version.get("pin_title") or "", max_chars=100
            )
        payload["hook"] = st.text_input("Accroche", value=version["hook"])
        if content["platform"] == "tiktok":
            scenes = st.text_area(
                "Scènes",
                value="\n".join(version.get("video_script") or []),
                height=140,
                help="Une scène par ligne.",
            )
            payload["video_script"] = [line.strip() for line in scenes.splitlines() if line.strip()]
        payload["body"] = st.text_area("Corps", value=version["body"], height=200)
        payload["cta"] = st.text_input("Appel à l'action", value=version.get("cta") or "")
        if content["platform"] == "pinterest":
            keywords = st.text_input(
                "Mots-clés",
                value=", ".join(version.get("keywords") or []),
                help="Séparés par des virgules.",
            )
            payload["keywords"] = split_words(keywords)
        elif content["platform"] != "email":
            hashtags = st.text_input(
                "Hashtags",
                value=", ".join(version.get("hashtags") or []),
                help="Séparés par des virgules, sans le #.",
            )
            payload["hashtags"] = split_words(hashtags)
        saved = st.form_submit_button("Enregistrer", type="primary", icon=":material/save:")
    if not saved:
        return None
    if not payload["hook"].strip() or not payload["body"].strip() or not payload["cta"].strip():
        api.show_error("L'accroche, le corps et l'appel à l'action sont obligatoires.")
        return None
    return shell.call(api.update_content, content_id, payload)


def best_variant_id(contents: list[dict[str, Any]], platform: str) -> str | None:
    """Ne classer que trois variantes évaluées selon le même barème et la même méthode."""
    variants = [item for item in contents if item["platform"] == platform]
    scores = [item["version"].get("quality_score") for item in variants]
    if len(scores) != 3 or not all(scores):
        return None
    if len({(score["method"], score["rubric_version"]) for score in scores}) != 1:
        return None
    totals = [score["total"] for score in scores]
    highest = max(totals)
    return variants[totals.index(highest)]["id"] if totals.count(highest) == 1 else None


def _points(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def _score_change(before: dict[str, Any] | None, after: dict[str, Any] | None) -> str:
    """Un changement de méthode ou de barème ne permet pas de mesurer un progrès."""
    if not before or not after:
        return ""
    if any(before[key] != after[key] for key in ("method", "rubric_version")):
        return ""
    delta = round(after["total"] - before["total"], 2)
    change = f"{delta:+g}".replace(".", ",") if delta else "stable"
    return f"{_points(before['total'])}/100 → {_points(after['total'])}/100 ({change})"


def _history_score(score: dict[str, Any] | None) -> str:
    if not score:
        return ""
    method = "Règles + IA" if score["method"] == "hybrid" else "Règles seules"
    return ui.badge(f"{_points(score['total'])}/100 · {method}", "indigo")


def _criterion_html(criterion: dict[str, Any]) -> str:
    points, limit = criterion["score"], criterion["max"]
    comment = criterion.get("ai_comment")
    feedback = f'<div dir="auto"><strong>IA</strong> · {escape(comment)}</div>' if comment else ""
    return (
        '<div class="mg-criterion">'
        f'<div class="mg-criterion-head"><span>{escape(criterion["label"])}</span>'
        f'<span dir="ltr">{_points(points)}/{limit}</span></div>'
        f'<div class="mg-criterion-track"><div style="width:{100 * points / limit:.1f}%">'
        "</div></div>"
        f'<div dir="auto">{escape(criterion["rule_comment"])}</div>{feedback}</div>'
    )


def _quality_panel(content: dict[str, Any], scope: str) -> dict[str, Any] | None:
    version = content["version"]
    score = version.get("quality_score")
    hybrid = score and score["method"] == "hybrid"
    title = "Qualité · Version non évaluée"
    if score:
        method = "40 % règles · 60 % IA" if hybrid else "Règles seules"
        title = f"Qualité · **{_points(score['total'])}/100** · {method}"
    with st.expander(title, icon=":material/analytics:"):
        if score:
            ui.render("".join(_criterion_html(item) for item in score["criteria"]))
            if score.get("recommendations") == []:
                ui.muted("Chaque critère atteint au moins 60 % de son maximum.")
        ui.muted("Ce score estime la qualité éditoriale. Il ne prédit pas l’engagement.")
        if not hybrid and st.button(
            "Compléter avec l’IA" if score else "Évaluer avec l’IA",
            key=f"analyze_{scope}_{version['id']}",
            icon=":material/auto_awesome:",
        ):
            with st.spinner("Évaluation de cette version…"):
                result = shell.call(api.analyze_version, version["id"])
            if result:
                return {**content, "version": {**version, "quality_score": result}}
    if score and score.get("recommendations"):
        return _recommendations(content, scope)
    return None


def _recommendations(content: dict[str, Any], scope: str) -> dict[str, Any] | None:
    """Une sélection par critère, même si plusieurs conseils portent sur le même point."""
    version = content["version"]
    score = version["quality_score"]
    criteria = {item["key"]: item for item in score["criteria"]}
    pending = sorted(score["recommendations"], key=lambda item: item["severity"] != "high")
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in pending:
        if not item["applied"]:
            grouped.setdefault(item["category"], []).append(item)
    if not grouped:
        return None

    key = f"{scope}_{version['id']}_{score['method']}"
    with st.expander(f"Recommandations · **{len(grouped)}**", icon=":material/tips_and_updates:"):
        ui.muted("Cochez les critères à retravailler. L’IA créera une nouvelle version.")
        selected = []
        for category, advice in grouped.items():
            criterion = criteria[category]
            points = f"{_points(criterion['score'])}/{criterion['max']}"
            priority = "haute" if advice[0]["severity"] == "high" else "moyenne"
            if st.checkbox(
                f"**{criterion['label']}** · {points} · Priorité {priority}",
                value=True,
                key=f"recommend_{key}_{category}",
            ):
                selected.append(category)
            for item in advice:
                ui.muted(item["message"])
        if not st.button(
            "Optimiser avec l’IA",
            key=f"optimize_{key}",
            icon=":material/auto_fix_high:",
            disabled=not selected,
        ):
            return None
        with st.spinner("Réécriture ciblée et évaluation de la nouvelle version…"):
            updated = shell.call(api.optimize_version, version["id"], selected)
        if updated:
            st.session_state[f"panel_{content['id']}"] = None
            new_version = updated["version"]
            change = _score_change(score, new_version.get("quality_score"))
            message = f"Version {new_version['version_no']} enregistrée."
            shell.flash(f"{message} {change}" if change else message)
        return updated


def _history(content: dict[str, Any]) -> None:
    versions = shell.call(api.list_versions, content["id"], default=[])
    current_id = content["version"]["id"]
    scores = {item["version_no"]: item.get("quality_score") for item in versions}
    blocks = []
    for version in versions:
        is_current = version["id"] == current_id
        score = version.get("quality_score")
        source_color = "orange" if version["source"] == "manual" else "violet"
        change = ""
        if version["source"] == "optimized":
            change = _score_change(scores.get(version["version_no"] - 1), score)
        used = ""
        if score:
            applied = {
                item["category"] for item in score.get("recommendations", []) if item["applied"]
            }
            labels = [c["label"] for c in score["criteria"] if c["key"] in applied]
            if labels:
                used = "Critères retenus pour la réécriture · " + ", ".join(labels)
        blocks.append(
            f"""
            <div class="mg-version{" current" if is_current else ""}">
                <div class="mg-version-head">
                    {ui.badge(f"Version {version['version_no']}", "indigo")}
                    {ui.badge(SOURCES.get(version["source"], version["source"]), source_color)}
                    {_history_score(score)}
                    {ui.badge("Version courante", "vert") if is_current else ""}
                    <span class="mg-variant-date">{_date(version["created_at"])}</span>
                </div>
                {f'<div class="mg-muted">Évolution du score · {change}</div>' if change else ""}
                {text_html(version, content["language"])}
                {f'<div class="mg-muted">{escape(used)}</div>' if used else ""}
            </div>
            """
        )
    ui.render(f'<div class="mg-versions">{"".join(blocks)}</div>')


def _publish_panel(content: dict[str, Any], scope: str) -> None:
    """Publication directe sur Facebook ou Instagram, après relecture et confirmation."""
    content_id, platform = content["id"], content["platform"]
    version = content["version"]
    status = shell.call(api.social_status, content["brand_id"])
    if not status:
        return
    network = status[platform]
    with st.container(key=f"publishpanel_{scope}_{content_id}"):
        for item in shell.call(api.list_publications, content_id, default=[])[:3]:
            if item["status"] == "published":
                link = f' — <a href="{escape(item["permalink"])}" target="_blank">voir la publication</a>' if item.get("permalink") else ""  # noqa: E501
                ui.render(
                    f'<p class="mg-muted">{ui.icon("check-circle")} Publié le '
                    f'{_date(item["created_at"])}{link}</p>'
                )
            else:
                ui.render(
                    f'<p class="mg-muted">{ui.icon("x-circle")} Échec le '
                    f'{_date(item["created_at"])} : {escape(item.get("error") or "")}</p>'
                )
        if not network["available"]:
            st.warning(network["reason"], icon=":material/link_off:")
            if st.button(
                "Ouvrir « Réseaux »", key=f"publishlink_{scope}_{content_id}", type="tertiary"
            ):
                shell.go("Réseaux")
            return
        if platform == "instagram" and not content.get("has_image"):
            st.info("Instagram nécessite un visuel. Créez-le avant de publier.")
            if st.button(
                "Créer le visuel", key=f"publishimage_{scope}_{content_id}", icon=":material/image:"
            ):
                st.session_state[f"panel_{content_id}"] = "image"
                st.rerun()
            return
        image_info = None
        image_confirmed = True
        if content.get("has_image"):
            image_info = shell.call(api.content_image_info, content_id)
            if not image_info:
                return
            if image_info["outdated"]:
                st.warning("L’image a été créée pour une version précédente du texte.")
                preview = shell.call(api.get_content_image, content_id)
                if not preview:
                    return
                st.image(preview, width=260)
                image_confirmed = st.checkbox(
                    "J’ai vérifié l’image et je souhaite la garder pour cette publication.",
                    key=f"keepimage_{scope}_{version['id']}_{image_info['created_at']}",
                )
        target = "la Page Facebook" if platform == "facebook" else "le compte Instagram"
        with_image = "avec son image" if content.get("has_image") else "sans image (texte seul)"
        ui.muted(
            f"Publication immédiate sur {target} « {network['account']} », {with_image}. "
            "Une publication envoyée ne se retire pas depuis MarketGen AI."
        )
        risky = bool(version.get("fact_checks") or version.get("warnings"))
        confirmed = True
        if risky:
            confirmed = st.checkbox(
                "J'ai relu les avertissements « À vérifier avant publication » ci-dessus et je "
                "publie ce texte tel quel.",
                key=f"publishconfirm_{scope}_{version['id']}",
            )
        if st.button(
            "Publier maintenant", key=f"publishgo_{scope}_{content_id}", type="primary",
            icon=":material/send:", disabled=not confirmed or not image_confirmed,
        ):  # fmt: skip
            with st.spinner("Envoi de la publication…"):
                done = shell.call(
                    api.publish_content,
                    content_id,
                    version["id"],
                    risky,
                    image_info["created_at"] if image_info else None,
                    bool(image_info and image_info["outdated"] and image_confirmed),
                )
            if done:
                st.session_state[f"panel_{content_id}"] = None
                shell.flash(f"Publié sur {platform_label(platform)}.")
                st.rerun()


EXPORT_FORMATS = (("pdf", "PDF", "application/pdf"), ("txt", "Texte (TXT)", "text/plain"))


def _export_panel(content: dict[str, Any], scope: str) -> None:
    """Téléchargement du contenu en PDF ou en texte brut."""
    content_id, version_id = content["id"], content["version"]["id"]
    with st.container(key=f"exportpanel_{scope}_{content_id}", horizontal=True):
        for file_format, label, mime in EXPORT_FORMATS:
            # Gardé en mémoire par version : pas de nouvel appel à chaque affichage.
            cache_key = f"export_{version_id}_{file_format}_{content.get('has_image')}"
            if cache_key not in st.session_state:
                data = shell.call(api.export_content, content_id, file_format)
                if not data:
                    return
                st.session_state[cache_key] = data
            st.download_button(
                f"Télécharger en {label}",
                data=st.session_state[cache_key],
                file_name=f"post-{content['platform']}-{content_id[:8]}.{file_format}",
                mime=mime,
                key=f"exportdl_{scope}_{content_id}_{file_format}",
                icon=":material/download:",
            )


def _plan_panel(content: dict[str, Any], scope: str) -> None:
    """Planifie ce contenu dans le calendrier (créé en brouillon, à valider ensuite)."""
    content_id = content["id"]
    with st.form(f"plan_form_{scope}_{content_id}", border=False):
        day_column, hour_column, pillar_column = st.columns(3)
        day = day_column.date_input(
            "Date de publication", value=date.today() + timedelta(days=1), format="DD/MM/YYYY"
        )
        hour = hour_column.time_input("Heure", value=time(10, 0), step=900)
        pillar = pillar_column.selectbox(
            "Pilier", [None, *PILLARS],
            format_func=lambda value: PILLARS[value] if value else "Automatique",
        )  # fmt: skip
        submitted = st.form_submit_button(
            "Ajouter au calendrier", type="primary", icon=":material/event:"
        )
    if submitted:
        entry = shell.call(
            api.plan_content, content["brand_id"], content_id, local_datetime(day, hour), pillar
        )
        if entry:
            st.session_state[f"panel_{content_id}"] = None
            shell.flash(
                f"Ajouté au calendrier le {day.strftime('%d/%m/%Y')} à {hour.strftime('%H:%M')}, "
                "en brouillon. Validez-le dans le Calendrier."
            )
            st.rerun()


HASHTAG_FAMILIES = (
    ("hashtags_brand", "Marque", "violet"),
    ("hashtags_niche", "Niche", "indigo"),
    ("hashtags_general", "Général", "gris"),
)


def _keywords_panel(content: dict[str, Any], scope: str) -> dict[str, Any] | None:
    """Mots-clés et hashtags proposés pour ce post : affichage par famille, copie, et
    application au post (crée une nouvelle version). Renvoie le contenu mis à jour."""
    content_id = content["id"]
    suggestions = content["version"].get("suggestions")
    if not suggestions:
        with st.spinner("Analyse du post…"):
            updated = shell.call(api.suggest_keywords, content_id)
        if not updated:
            st.session_state[f"panel_{content_id}"] = None
        return updated

    hashtags = [tag for name, _, _ in HASHTAG_FAMILIES for tag in suggestions[name]]
    rows = [
        '<div class="mg-variant-sublabel">Mots-clés du post</div>'
        + ui.badges(suggestions["keywords"], "vert")
    ]
    for name, label, color in HASHTAG_FAMILIES:
        if suggestions[name]:
            rows.append(
                f'<div class="mg-variant-sublabel">Hashtags — {label}</div>'
                + ui.badges([f"#{tag}" for tag in suggestions[name]], color)
            )
    with st.container(key=f"keywordspanel_{scope}_{content_id}"):
        ui.render(f'<div class="mg-suggestions">{"".join(rows)}</div>')
        ui.render(fact_checks_html(suggestions))
        with st.container(key=f"keywordsactions_{scope}_{content_id}", horizontal=True):
            copy_button(" ".join(f"#{tag}" for tag in hashtags), f"kw_{scope}_{content_id}")
            apply = st.button(
                "Appliquer au post", key=f"kwapply_{scope}_{content_id}", type="tertiary",
                icon=":material/check:",
                help="Remplace les hashtags du post par ceux-ci (nouvelle version).",
            )  # fmt: skip
            again = st.button(
                "Refaire l'analyse", key=f"kwredo_{scope}_{content_id}", type="tertiary",
                icon=":material/autorenew:",
            )  # fmt: skip
    if apply:
        payload: dict[str, Any] = {"hashtags": hashtags}
        if content["platform"] == "pinterest":
            payload = {"keywords": suggestions["keywords"]}
        updated = shell.call(api.update_content, content_id, payload)
        if updated:
            st.session_state[f"panel_{content_id}"] = None
            shell.flash("Hashtags appliqués dans une nouvelle version du post.")
        return updated
    if again:
        with st.spinner("Analyse du post…"):
            return shell.call(api.suggest_keywords, content_id)
    return None


def _image_panel(content: dict[str, Any], scope: str) -> None:
    """Visuel du contenu : aperçu, téléchargement, et bouton pour le refaire."""
    content_id = content["id"]
    cache_key = f"image_{content_id}"
    note_key = f"image_note_{content_id}"

    def create() -> None:
        with st.spinner("Création de l'image…"):
            info = shell.call(api.create_content_image, content_id)
        if info:
            st.session_state.pop(cache_key, None)
            st.session_state[note_key] = info.get("note")
            content["has_image"] = True

    if not content.get("has_image"):
        create()
    if not content.get("has_image"):
        # Échec : on referme le panneau pour ne pas relancer la création à chaque affichage.
        st.session_state[f"panel_{content_id}"] = None
        return
    if cache_key not in st.session_state:
        data = shell.call(api.get_content_image, content_id)
        if not data:
            return
        st.session_state[cache_key] = data
    data = st.session_state[cache_key]

    with st.container(key=f"imagepanel_{scope}_{content_id}"):
        st.image(data, width=360)
        if st.session_state.get(note_key):
            st.caption(st.session_state[note_key])
        with st.container(key=f"imageactions_{scope}_{content_id}", horizontal=True):
            st.download_button(
                "Télécharger l'image",
                data=data,
                file_name=f"post-{content['platform']}-{content_id[:8]}.png",
                mime="image/png",
                key=f"imgdl_{scope}_{content_id}",
                icon=":material/download:",
            )
            if st.button(
                "Refaire l'image", key=f"imgredo_{scope}_{content_id}", type="tertiary",
                icon=":material/autorenew:",
                help="À utiliser après avoir modifié ou régénéré le texte.",
            ):  # fmt: skip
                create()
                st.rerun()


def variant_card(
    content: dict[str, Any], *, scope: str, show_platform: bool = False, best_score: bool = False
) -> dict[str, Any] | None:
    """Renvoie le contenu mis à jour après régénération, édition, évaluation ou optimisation."""
    version, content_id = content["version"], content["id"]
    label, color = VARIANTS.get(content["variant_type"], (content["variant_type"], "gris"))
    panel = st.session_state.get(f"panel_{content_id}")
    updated: dict[str, Any] | None = None

    platform_badge = ""
    if show_platform:
        icon_name = PLATFORMS.get(content["platform"], ("", "globe"))[1]
        platform_badge = (
            f'<span class="mg-badge mg-badge-gris">{ui.icon(icon_name)}&nbsp;'
            f"{escape(platform_label(content['platform']))}</span>"
        )
    source_color = "orange" if version["source"] == "manual" else "violet"
    warnings = "".join(
        f'<div class="mg-variant-warning">{ui.icon("exclamation-triangle")}'
        f"<span>{escape(warning)}.</span></div>"
        for warning in version.get("warnings", [])
    )

    with st.container(key=f"variant_{scope}_{content_id}"):
        ui.render(
            f"""
            <div class="mg-variant">
                <div class="mg-variant-meta">
                    {platform_badge}
                    {ui.badge(label, color)}
                    {ui.badge("Meilleur score", "vert") if best_score else ""}
                    {ui.badge(f"Version {version['version_no']}", "gris")}
                    {ui.badge(SOURCES.get(version["source"], version["source"]), source_color)}
                    <span class="mg-variant-date">{_date(version["created_at"])}</span>
                </div>
                {text_html(version, content["language"])}
                {counter_html(version)}
                {warnings}
                {fact_checks_html(version)}
            </div>
            """
        )
        updated = _quality_panel(content, scope)
        if updated:
            return updated
        with st.container(key=f"variantactions_{scope}_{content_id}", horizontal=True):
            copy_button(plain_text(content), f"{scope}_{content_id}")
            regenerate = st.button(
                "Régénérer", key=f"regen_{scope}_{content_id}", type="tertiary",
                icon=":material/autorenew:",
            )  # fmt: skip
            if st.button(
                "Modifier", key=f"editbtn_{scope}_{content_id}", type="tertiary",
                icon=":material/edit:",
            ):  # fmt: skip
                _toggle("edit", content_id)
                st.rerun()
            if content["platform"] != "email" and st.button(
                "Mots-clés", key=f"kwbtn_{scope}_{content_id}", type="tertiary",
                icon=":material/tag:",
            ):  # fmt: skip
                _toggle("keywords", content_id)
                st.rerun()
            if st.button(
                "Voir l'image" if content.get("has_image") else "Créer l'image",
                key=f"imgbtn_{scope}_{content_id}", type="tertiary", icon=":material/image:",
            ):  # fmt: skip
                _toggle("image", content_id)
                st.rerun()
            if st.button(
                "Planifier", key=f"planbtn_{scope}_{content_id}", type="tertiary",
                icon=":material/event:",
            ):  # fmt: skip
                _toggle("plan", content_id)
                st.rerun()
            if content["platform"] in ("facebook", "instagram") and st.button(
                "Publier", key=f"publishbtn_{scope}_{content_id}", type="tertiary",
                icon=":material/send:",
            ):  # fmt: skip
                _toggle("publish", content_id)
                st.rerun()
            if st.button(
                "Exporter", key=f"exportbtn_{scope}_{content_id}", type="tertiary",
                icon=":material/download:",
            ):  # fmt: skip
                _toggle("export", content_id)
                st.rerun()
            if st.button(
                f"Historique ({content['version_count']})", key=f"hist_{scope}_{content_id}",
                type="tertiary", icon=":material/history:",
            ):  # fmt: skip
                _toggle("history", content_id)
                st.rerun()

        if regenerate:
            with st.spinner("Rédaction et évaluation d'une nouvelle version…"):
                updated = shell.call(api.regenerate_content, content_id)
            if updated:
                st.session_state[f"panel_{content_id}"] = None
                shell.flash("Nouvelle version générée.")
        elif panel == "edit":
            updated = _edit_form(content)
            if updated:
                st.session_state[f"panel_{content_id}"] = None
                shell.flash("Vos modifications sont enregistrées dans une nouvelle version.")
        elif panel == "history":
            _history(content)
        elif panel == "image":
            _image_panel(content, scope)
        elif panel == "publish":
            _publish_panel(content, scope)
        elif panel == "export":
            _export_panel(content, scope)
        elif panel == "plan":
            _plan_panel(content, scope)
        elif panel == "keywords":
            updated = _keywords_panel(content, scope)
    return updated
