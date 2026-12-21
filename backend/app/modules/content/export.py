"""Export des contenus en texte brut ou en PDF, rangés par réseau puis par angle."""

import io
import re
import uuid
from datetime import datetime
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from app.ai.images import FONT_DIRS, is_arabic
from app.ai.rules import get_rules
from app.modules.content.schemas import ContentRead

VARIANT_LABELS = {
    "emotional": "Émotionnelle",
    "informative": "Informative",
    "promotional": "Promotionnelle",
}
VARIANT_ORDER = list(VARIANT_LABELS)
SOURCE_LABELS = {
    "generated": "générée par l'IA",
    "manual": "modifiée à la main",
    "optimized": "optimisée avec l’IA",
}
# Émojis et pictogrammes : absents des polices du PDF.
_PICTOGRAMS = re.compile(
    "[\U0001f000-\U0001faff☀-➿⬀-⯿️‍\U000e0020-\U000e007f]"
)


def platform_label(platform: str) -> str:
    return get_rules(platform).label


def organize(contents: list[ContentRead]) -> list[tuple[str, list[ContentRead]]]:
    """Réseau -> contenus, du plus récent au plus ancien, les angles dans l'ordre habituel."""
    groups: dict[str, list[ContentRead]] = {}
    for content in contents:
        groups.setdefault(content.platform, []).append(content)

    def rank(content: ContentRead) -> tuple:
        variant = content.variant_type or ""
        order = VARIANT_ORDER.index(variant) if variant in VARIANT_ORDER else len(VARIANT_ORDER)
        return (-content.created_at.timestamp(), order)

    return [
        (platform, sorted(items, key=rank))
        for platform, items in sorted(groups.items(), key=lambda pair: platform_label(pair[0]))
    ]


def _heading(content: ContentRead) -> str:
    variant = VARIANT_LABELS.get(content.variant_type or "", content.variant_type or "")
    source = SOURCE_LABELS.get(content.version.source, content.version.source)
    return (
        f"{variant} — version {content.version.version_no} ({source}), "
        f"{content.created_at.strftime('%d/%m/%Y')}"
    )


def _fields(content: ContentRead) -> list[tuple[str, str]]:
    """(libellé, texte) des champs renseignés, dans l'ordre de lecture."""
    version = content.version
    fields: list[tuple[str, str]] = []
    if version.pin_title:
        fields.append(("Titre d'épingle", version.pin_title))
    if version.email_subject:
        fields.append(("Objet", version.email_subject))
    if version.email_preview:
        fields.append(("Aperçu", version.email_preview))
    fields.append(("Accroche", version.hook))
    if version.video_script:
        fields.append(("Scènes", "\n".join(version.video_script)))
    fields.append(("Texte", version.body))
    if version.cta:
        fields.append(("Appel à l'action", version.cta))
    if version.hashtags:
        fields.append(("Hashtags", " ".join(f"#{tag}" for tag in version.hashtags)))
    if version.keywords:
        fields.append(("Mots-clés", ", ".join(version.keywords)))
    return fields


def _checks(content: ContentRead) -> list[str]:
    notes = [f"{warning}." for warning in content.version.warnings]
    for check in content.version.fact_checks:
        terms = ", ".join(f"« {term} »" for term in check.terms)
        notes.append(f"À vérifier avant publication — {check.label} : {terms}.")
    return notes


# --------------------------------------------------------------------------- #
# Texte brut
# --------------------------------------------------------------------------- #
def export_txt(brand_name: str, contents: list[ContentRead], now: datetime) -> str:
    lines = [
        f"{brand_name} — contenus",
        f"Export du {now.strftime('%d/%m/%Y à %H:%M')} — {len(contents)} contenu(s)",
        "",
    ]
    for platform, items in organize(contents):
        title = f"{platform_label(platform).upper()} ({len(items)})"
        lines += ["=" * 72, title, "=" * 72, ""]
        for content in items:
            lines += [_heading(content), "-" * 72]
            for label, text in _fields(content):
                lines += [f"[{label}]", text, ""]
            for note in _checks(content):
                lines.append(f"! {note}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #
def _font_file(*names: str) -> str | None:
    for name in names:
        for directory in FONT_DIRS:
            if (Path(directory) / name).exists():
                return str(Path(directory) / name)
    return None


class _Document(FPDF):
    def __init__(self, footer_text: str) -> None:
        super().__init__(format="A4")
        self.footer_text = footer_text
        self.set_margins(18, 18, 18)
        self.set_auto_page_break(True, margin=20)
        regular = _font_file("NotoSans-Regular.ttf")
        bold = _font_file("NotoSans-Bold.ttf")
        arabic = _font_file("NotoSansArabic-Regular.ttf", "NotoNaskhArabic-Regular.ttf")
        self.unicode = bool(regular and bold)
        if self.unicode:
            self.add_font("Texte", "", regular)
            self.add_font("Texte", "B", bold)
            if arabic:
                self.add_font("Arabe", "", arabic)
                self.set_fallback_fonts(["Arabe"], exact_match=False)
            self.set_text_shaping(True)
        self.family = "Texte" if self.unicode else "Helvetica"

    def clean(self, text: str) -> str:
        text = _PICTOGRAMS.sub("", text or "")
        if not self.unicode:  # hors Docker : police intégrée, latin-1 seulement
            text = text.encode("latin-1", "replace").decode("latin-1")
        return "\n".join(" ".join(line.split()) for line in text.splitlines()).strip()

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font(self.family, "", 8)
        self.set_text_color(120, 126, 145)
        self.cell(0, 6, self.clean(f"{self.footer_text} — page {self.page_no()}"), align="C")

    def block(self, text: str, *, size: float, bold: bool = False, color=(28, 31, 43)) -> None:
        text = self.clean(text)
        if not text:
            return
        self.set_font(self.family, "B" if bold else "", size)
        self.set_text_color(*color)
        self.multi_cell(
            0, size * 0.52, text, align="R" if is_arabic(text) else "L",
            new_x=XPos.LMARGIN, new_y=YPos.NEXT,
        )  # fmt: skip


def export_pdf(
    brand_name: str,
    contents: list[ContentRead],
    now: datetime,
    images: dict[uuid.UUID, bytes] | None = None,
) -> bytes:
    images = images or {}
    pdf = _Document(f"{brand_name} — contenus — export du {now.strftime('%d/%m/%Y')}")
    pdf.set_title(f"{brand_name} — contenus")
    pdf.add_page()
    pdf.block(brand_name, size=22, bold=True, color=(30, 27, 75))
    pdf.block(
        f"Contenus exportés le {now.strftime('%d/%m/%Y à %H:%M')} — {len(contents)} contenu(s)",
        size=10, color=(90, 96, 120),
    )  # fmt: skip
    pdf.ln(2)

    for platform, items in organize(contents):
        pdf.ln(4)
        pdf.set_fill_color(49, 46, 129)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font(pdf.family, "B", 12)
        pdf.cell(
            0, 9, pdf.clean(f"  {platform_label(platform)} ({len(items)})"), fill=True,
            new_x=XPos.LMARGIN, new_y=YPos.NEXT,
        )  # fmt: skip
        for content in items:
            if pdf.get_y() > 235:
                pdf.add_page()
            pdf.ln(4)
            pdf.block(_heading(content), size=10, bold=True, color=(79, 70, 229))
            pdf.set_draw_color(213, 216, 227)
            pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.w - pdf.r_margin, pdf.get_y() + 1)
            pdf.ln(3)
            for label, text in _fields(content):
                pdf.block(label.upper(), size=7.5, bold=True, color=(100, 116, 139))
                pdf.block(text, size=12 if label == "Accroche" else 10, bold=label == "Accroche")
                pdf.ln(2)
            for note in _checks(content):
                pdf.block(note, size=9, color=(180, 83, 9))
            picture = images.get(content.id)
            if picture:
                width = 70
                if pdf.get_y() > 180:
                    pdf.add_page()
                pdf.ln(2)
                pdf.image(io.BytesIO(picture), x=pdf.l_margin, w=width)
                pdf.ln(2)
    return bytes(pdf.output())
