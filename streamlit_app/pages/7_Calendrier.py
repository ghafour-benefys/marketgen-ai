"""Calendrier éditorial : contenus planifiés du mois, dates de publication et statuts."""

import calendar as month_calendar
from datetime import date, datetime, time, timedelta
from html import escape

import streamlit as st

import api_client as api
from ui import components as ui
from ui import shell
from ui.constants import (
    CALENDAR_ACTIONS,
    CALENDAR_STATUSES,
    PILLARS,
    PLATFORMS,
    VARIANTS,
    platform_label,
)
from ui.content_view import APP_TIMEZONE, local_datetime

MONTHS = [
    "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
    "octobre", "novembre", "décembre",
]  # fmt: skip
WEEKDAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]

ctx = shell.setup_page("Calendrier")
ui.page_header(
    "Calendrier",
    "Planifiez vos contenus, fixez leur date de publication et suivez leur statut.",
    icon_name="calendar3",
)

brand = ctx.active_brand
if brand is None:
    if ui.empty_state(
        "🏷️",
        "Aucune marque pour le moment",
        "Créez une marque, générez des contenus, puis planifiez-les ici.",
        "Créer une marque",
        key="calendar_brand",
    ):
        st.session_state["brands_view"] = "create"
        shell.go("Marques")
    st.stop()

# --------------------------------------------------------------------------- #
# Mois affiché
# --------------------------------------------------------------------------- #
today = datetime.now(APP_TIMEZONE).date()
first = st.session_state.setdefault("calendar_month", today.replace(day=1))


def _shift(months: int) -> None:
    index = first.year * 12 + first.month - 1 + months
    st.session_state["calendar_month"] = date(index // 12, index % 12 + 1, 1)


with st.container(key="calendar_nav", horizontal=True, vertical_alignment="center"):
    if st.button("Mois précédent", icon=":material/chevron_left:", type="tertiary"):
        _shift(-1)
        st.rerun()
    month_title = f"{MONTHS[first.month - 1].capitalize()} {first.year}"
    ui.render(f'<div class="mg-cal-title">{month_title}</div>')
    if st.button("Mois suivant", icon=":material/chevron_right:", type="tertiary"):
        _shift(1)
        st.rerun()
    if first != today.replace(day=1) and st.button("Aujourd'hui", type="tertiary"):
        st.session_state["calendar_month"] = today.replace(day=1)
        st.rerun()

next_first = (first + timedelta(days=32)).replace(day=1)
entries = shell.call(
    api.list_calendar,
    brand["id"],
    local_datetime(first, time(0, 0)),
    local_datetime(next_first, time(0, 0)),
    default=[],
)
for entry in entries:
    entry["local"] = datetime.fromisoformat(entry["scheduled_at"]).astimezone(APP_TIMEZONE)

# --------------------------------------------------------------------------- #
# Grille du mois
# --------------------------------------------------------------------------- #
by_day: dict[int, list[dict]] = {}
for entry in entries:
    by_day.setdefault(entry["local"].day, []).append(entry)

cells = [f'<div class="mg-cal-head">{name}</div>' for name in WEEKDAYS]
for week in month_calendar.Calendar(firstweekday=0).monthdayscalendar(first.year, first.month):
    for day in week:
        if not day:
            cells.append('<div class="mg-cal-day mg-cal-off"></div>')
            continue
        chips = "".join(
            f'<div class="mg-cal-chip mg-tint-{CALENDAR_STATUSES[item["status"]][1]}" '
            f'title="{escape(item["title"])}">'
            f'{ui.icon(PLATFORMS.get(item["platform"], ("", "globe"))[1])}'
            f'<span>{item["local"].strftime("%H:%M")}</span></div>'
            for item in by_day.get(day, [])
        )
        current = " mg-cal-today" if date(first.year, first.month, day) == today else ""
        cells.append(
            f'<div class="mg-cal-day{current}"><div class="mg-cal-num">{day}</div>{chips}</div>'
        )
legend = "".join(ui.badge(label, color) for label, color in CALENDAR_STATUSES.values())
ui.render(
    f'<div class="mg-cal-grid">{"".join(cells)}</div><div class="mg-cal-legend">{legend}</div>'
)

# --------------------------------------------------------------------------- #
# Entrées du mois
# --------------------------------------------------------------------------- #
ui.render('<div class="mg-results-title">Publications du mois</div>')
if not entries:
    if ui.empty_state(
        "🗓️",
        "Rien de planifié ce mois-ci",
        "Dans la Bibliothèque ou le Studio, cliquez sur « Planifier » sous un contenu pour "
        "lui donner une date de publication.",
        "Ouvrir la Bibliothèque",
        key="calendar_empty",
    ):
        shell.go("Bibliothèque")
    st.stop()

counts: dict[str, int] = {}
for entry in entries:
    if entry["pillar"]:
        counts[entry["pillar"]] = counts.get(entry["pillar"], 0) + 1
if counts:
    mix = " · ".join(f"{PILLARS[key]} : {counts[key]}" for key in PILLARS if key in counts)
    ui.muted(f"{len(entries)} publication(s). Répartition : {mix}.")

for entry in entries:
    entry_id = entry["id"]
    status_label, status_color = CALENDAR_STATUSES[entry["status"]]
    variant = VARIANTS.get(entry["variant_type"] or "", ("", "gris"))
    badges = [
        f'<span class="mg-badge mg-badge-gris">'
        f'{ui.icon(PLATFORMS.get(entry["platform"], ("", "globe"))[1])}&nbsp;'
        f'{escape(platform_label(entry["platform"]))}</span>',
        ui.badge(status_label, status_color),
    ]
    if variant[0]:
        badges.append(ui.badge(variant[0], variant[1]))
    if entry["pillar"]:
        badges.append(ui.badge(PILLARS.get(entry["pillar"], entry["pillar"]), "gris"))
    if entry["has_image"]:
        badges.append(ui.badge("Avec image", "violet"))
    published = ""
    if entry["published_at"]:
        moment = datetime.fromisoformat(entry["published_at"]).astimezone(APP_TIMEZONE)
        published = f" · marqué publié le {moment.strftime('%d/%m/%Y à %H:%M')}"

    with st.container(key=f"calentry_{entry_id}"):
        ui.render(
            f"""
            <div class="mg-cal-entry">
                <div class="mg-cal-when">{entry["local"].strftime("%d/%m/%Y")}
                    <strong>{entry["local"].strftime("%H:%M")}</strong></div>
                <div class="mg-cal-what">
                    <div class="mg-variant-meta">{"".join(badges)}</div>
                    <div class="mg-cal-entry-title">{escape(entry["title"])}</div>
                    <div class="mg-variant-date">{escape(published.removeprefix(" · "))}</div>
                </div>
            </div>
            """
        )
        with st.container(key=f"calactions_{entry_id}", horizontal=True):
            for position, target in enumerate(entry["next_statuses"]):
                clicked = st.button(
                    CALENDAR_ACTIONS[target], key=f"calstatus_{entry_id}_{target}",
                    type="secondary" if position == 0 else "tertiary",
                )  # fmt: skip
                if clicked and shell.call(api.update_calendar_entry, entry_id, {"status": target}):
                    shell.flash(f"Statut : {CALENDAR_STATUSES[target][0].lower()}.")
                    st.rerun()
            if st.button(
                "Changer la date", key=f"calmove_{entry_id}", type="tertiary",
                icon=":material/edit_calendar:",
            ):  # fmt: skip
                opened = st.session_state.get("calendar_edit") == entry_id
                st.session_state["calendar_edit"] = None if opened else entry_id
                st.rerun()
            if st.button(
                "Retirer", key=f"caldel_{entry_id}", type="tertiary", icon=":material/delete:",
                help="Retire la publication du calendrier ; le contenu reste dans la Bibliothèque.",
            ):  # fmt: skip
                shell.call(api.delete_calendar_entry, entry_id)
                shell.flash("Publication retirée du calendrier.")
                st.rerun()

        if st.session_state.get("calendar_edit") == entry_id:
            with st.form(f"calform_{entry_id}", border=False):
                day_column, hour_column, pillar_column = st.columns(3)
                day = day_column.date_input(
                    "Date de publication", value=entry["local"].date(), format="DD/MM/YYYY"
                )
                hour = hour_column.time_input(
                    "Heure", value=entry["local"].time().replace(second=0, microsecond=0), step=900
                )
                options = [None, *PILLARS]
                pillar = pillar_column.selectbox(
                    "Pilier", options,
                    index=options.index(entry["pillar"]) if entry["pillar"] in options else 0,
                    format_func=lambda value: PILLARS[value] if value else "Aucun",
                )  # fmt: skip
                if st.form_submit_button("Enregistrer", type="primary", icon=":material/save:"):
                    changes = {"scheduled_at": local_datetime(day, hour), "pillar": pillar}
                    if shell.call(api.update_calendar_entry, entry_id, changes):
                        st.session_state["calendar_edit"] = None
                        st.session_state["calendar_month"] = day.replace(day=1)
                        shell.flash("Date de publication mise à jour.")
                        st.rerun()

ui.muted(
    "Le calendrier organise votre travail : il ne publie rien tout seul. Un contenu doit être "
    "validé avant d'être planifié."
)
