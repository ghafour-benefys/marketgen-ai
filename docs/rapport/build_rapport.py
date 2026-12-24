"""Assemble le rapport final (Markdown -> .docx) avec python-docx.

Usage : python build_rapport.py <dossier_sources> <racine_depot> <sortie.docx>

Conventions des fichiers Markdown :
  # Titre / #* Titre      titre de niveau 1 (nouvelle page)
  ## , ###                titres de niveaux 2 et 3
  Table: légende          légende du tableau qui suit (« Table: - » : sans légende)
  ![légende](image){w=15} figure (w ou h en centimètres), chemin relatif à docs/images
  @include chemin         insère un fichier du dépôt en bloc de code
  #toc, #lof, #lot        table des matières, liste des figures, liste des tableaux
"""

import re
import sys
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image, ImageOps

FONT = "Times New Roman"
MONO = "Consolas"
PROJECT = "MarketGen AI"
SUBTITLE = "Plateforme intelligente de génération et d'optimisation de contenu marketing"
MEMBERS = [
    "Abdelghafour Mikali",
    "Mohamed Aouijil",
    "Diaa Abou Amer Eddine",
    "Ayman Elgarnaoui",
]
SCHOOL = "[NOM DE L'ÉTABLISSEMENT]"
SUPERVISOR = "[NOM DE L'ENCADRANT]"
MODULE = "Développement des Applications Intelligentes"
YEAR = "2025–2026"
ORDER = ["front", "ch1", "ch2", "ch3", "ch4", "ch5", "ch6", "ch7", "fin", "biblio", "annexes"]
TEXT_WIDTH_CM = 16.0
MAX_FIG_HEIGHT_CM = 20.5
DARK = RGBColor(0x1F, 0x2A, 0x44)
GREY = RGBColor(0x55, 0x5E, 0x70)
TMP = Path(tempfile.mkdtemp(prefix="rapport-"))

INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)")


def set_font(run, name=FONT, size=None, bold=None, italic=None, color=None):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.append(fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fonts.set(qn(attr), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color


def add_inline(paragraph, text, size=None, bold=None, italic=None, color=None):
    """Ajoute un texte avec **gras**, *italique* et `code`."""
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = paragraph.add_run(part[2:-2])
            set_font(run, size=size, bold=True, italic=italic, color=color)
        elif part.startswith("`") and part.endswith("`"):
            code_size = (size or 12) - 1.5
            run = paragraph.add_run(part[1:-1])
            set_font(run, name=MONO, size=code_size, bold=bold, color=color)
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            set_font(paragraph.add_run(part[1:-1]), size=size, bold=bold, italic=True, color=color)
        else:
            set_font(paragraph.add_run(part), size=size, bold=bold, italic=italic, color=color)


def shade(element, fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    element.append(shd)


def add_field(paragraph, instruction, placeholder=""):
    """Insère un champ Word (PAGE, TOC…), mis à jour à l'ouverture par Word."""
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    begin.set(qn("w:dirty"), "true")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = placeholder
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for node in (begin, instr, separate, text, end):
        run._element.append(node)
    set_font(run)
    return run


def paragraph_border(paragraph, side="bottom", color="9AA3B5", size="6"):
    ppr = paragraph._element.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    edge = OxmlElement(f"w:{side}")
    edge.set(qn("w:val"), "single")
    edge.set(qn("w:sz"), size)
    edge.set(qn("w:space"), "4")
    edge.set(qn("w:color"), color)
    borders.append(edge)
    ppr.append(borders)


def configure_styles(doc):
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(12)
    normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT)
    normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:cs"), FONT)
    fmt = normal.paragraph_format
    fmt.line_spacing = 1.15
    fmt.space_after = Pt(6)
    fmt.space_before = Pt(0)
    fmt.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    fmt.widow_control = True

    specs = {
        "Heading 1": (20, True, False, 0, 14),
        "Heading 2": (15, True, False, 12, 6),
        "Heading 3": (12.5, True, True, 9, 4),
    }
    for name, (size, bold, italic, before, after) in specs.items():
        style = styles[name]
        style.font.name = FONT
        style.font.size = Pt(size)
        style.font.bold = bold
        style.font.italic = italic
        style.font.color.rgb = DARK
        rfonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rfonts.set(qn(attr), FONT)
        for theme_attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            if rfonts.get(qn(theme_attr)) is not None:
                del rfonts.attrib[qn(theme_attr)]
        pf = style.paragraph_format
        pf.space_before = Pt(before)
        pf.space_after = Pt(after)
        pf.keep_with_next = True
        pf.line_spacing = 1.15
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
    styles["Heading 1"].paragraph_format.page_break_before = True

    for name in ("Legende Figure", "Legende Tableau"):
        style = styles.add_style(name, 1)
        style.base_style = normal
        style.font.name = FONT
        style.font.size = Pt(10.5)
        style.font.italic = True
        pf = style.paragraph_format
        pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf.line_spacing = 1.1
    styles["Legende Figure"].paragraph_format.space_before = Pt(4)
    styles["Legende Figure"].paragraph_format.space_after = Pt(12)
    styles["Legende Tableau"].paragraph_format.space_before = Pt(8)
    styles["Legende Tableau"].paragraph_format.space_after = Pt(4)
    styles["Legende Tableau"].paragraph_format.keep_with_next = True

    for level in (1, 2, 3):
        name = f"TOC {level}"
        existing = [style.name for style in styles]
        toc = styles[name] if name in existing else styles.add_style(name, 1)
        toc.base_style = normal
        toc.font.name = FONT
        toc.font.size = Pt(12 if level == 1 else 11)
        toc.font.bold = level == 1
        pf = toc.paragraph_format
        pf.left_indent = Cm(0.6 * (level - 1))
        pf.space_after = Pt(2)
        pf.space_before = Pt(5 if level == 1 else 0)
        pf.line_spacing = 1.1
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT


def configure_page(section):
    section.page_height = Cm(29.7)
    section.page_width = Cm(21.0)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Cm(2.5))
    section.header_distance = Cm(1.25)
    section.footer_distance = Cm(1.25)


def header_footer(section):
    section.different_first_page_header_footer = True
    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    header.paragraph_format.space_after = Pt(0)
    run = header.add_run(f"{PROJECT} — Rapport final")
    set_font(run, size=10, italic=True, color=GREY)
    paragraph_border(header)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.paragraph_format.space_after = Pt(0)
    run = add_field(footer, "PAGE", "1")
    run.font.size = Pt(10.5)


def cover(doc):
    def line(text, size, bold=False, italic=False, before=0, after=6, color=None):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(after)
        p.paragraph_format.line_spacing = 1.15
        set_font(p.add_run(text), size=size, bold=bold, italic=italic, color=color)
        return p

    line(SCHOOL, 15, bold=True, before=6, after=4)
    line(f"Module : {MODULE}", 13, after=0)
    rule = line("", 4, before=10, after=70)
    paragraph_border(rule, color="1F2A44", size="12")
    line("RAPPORT DE PROJET", 14, bold=True, after=26, color=GREY)
    line(PROJECT, 40, bold=True, after=14, color=DARK)
    line(SUBTITLE, 16, italic=True, after=90)

    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    left, right = table.rows[0].cells
    columns = ((left, "Réalisé par", MEMBERS), (right, "Encadré par", [SUPERVISOR]))
    for cell, title, names in columns:
        cell.width = Cm(8)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(6)
        set_font(p.add_run(title), size=12, bold=True, color=GREY)
        for name in names:
            q = cell.add_paragraph()
            q.alignment = WD_ALIGN_PARAGRAPH.CENTER
            q.paragraph_format.space_after = Pt(2)
            q.paragraph_format.line_spacing = 1.15
            set_font(q.add_run(name), size=13)
    rule = line("", 4, before=110, after=10)
    paragraph_border(rule, color="1F2A44", size="12")
    line(f"Année universitaire : {YEAR}", 13, bold=True, after=0)


def parse_figure(line):
    match = re.match(
        r"!\[(.*?)\]\((.*?)\)(?:\{(w|h)=([\d.]+)(?:,crop=(\d+):(\d+):(\d+):(\d+))?\})?\s*$", line
    )
    if not match:
        return None
    caption, path, axis, value, *crop = match.groups()
    box = tuple(int(v) for v in crop) if crop[0] else None
    return caption, path, axis, float(value) if value else None, box


def prepared_image(images, path, box):
    """Les captures d'écran reçoivent un filet gris ; un recadrage est possible."""
    file = images / path
    if not path.startswith("screens/"):
        return file
    with Image.open(file) as im:
        im = im.convert("RGB")
        if box:
            im = im.crop(box)
        framed = ImageOps.expand(im, border=2, fill="#C5CAD6")
        name = Path(path).stem + ("-" + "-".join(map(str, box)) if box else "") + ".png"
        target = TMP / name
        framed.save(target)
    return target


def add_figure(doc, images, caption, path, axis, value, box=None):
    file = prepared_image(images, path, box)
    with Image.open(file) as im:
        width_px, height_px = im.size
    ratio = height_px / width_px
    width = TEXT_WIDTH_CM
    if axis == "w":
        width = min(value, TEXT_WIDTH_CM)
    elif axis == "h":
        width = min(value / ratio, TEXT_WIDTH_CM)
    if width * ratio > MAX_FIG_HEIGHT_CM:
        width = MAX_FIG_HEIGHT_CM / ratio
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    p.add_run().add_picture(str(file), width=Cm(width))
    cap = doc.add_paragraph(style="Legende Figure")
    add_inline(cap, caption, size=10.5, italic=True)


def cell_borders(table):
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), "4")
        node.set(qn("w:space"), "0")
        node.set(qn("w:color"), "8A93A6")
        borders.append(node)
    tbl_pr.append(borders)


def add_table(doc, rows, caption):
    if caption and caption != "-":
        cap = doc.add_paragraph(style="Legende Tableau")
        add_inline(cap, caption, size=10.5, italic=True)
    columns = len(rows[0])
    table = doc.add_table(rows=len(rows), cols=columns)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    cell_borders(table)
    size = 10 if columns <= 4 else (9.5 if columns <= 6 else 8.5)
    char_cm = size * 0.0205
    minimum, weight = [], []
    for col in range(columns):
        cells = [row[col] for row in rows]
        longest = 0.0
        for r, cell in enumerate(cells):
            mono = "`" in cell
            for word in re.sub(r"[*`]", "", cell).replace("/", "/ ").split():
                factor = 1.32 if r == 0 else (1.05 if mono else 1.0)
                longest = max(longest, len(word) * char_cm * factor)
        minimum.append(longest + 0.40)
        plain = [re.sub(r"[*`]", "", c) for c in cells]
        weight.append(max(sum(len(c) for c in plain) / len(plain), 4))
    spare = TEXT_WIDTH_CM - sum(minimum)
    if spare > 0:
        need = [max(w * char_cm * 1.0 - m, 0.1) for w, m in zip(weight, minimum, strict=True)]
        total_need = sum(need)
        widths = [m + spare * n / total_need for m, n in zip(minimum, need, strict=True)]
    else:
        widths = [m * TEXT_WIDTH_CM / sum(minimum) for m in minimum]
    for r, row in enumerate(rows):
        tr = table.rows[r]
        tr_pr = tr._tr.get_or_add_trPr()
        cant_split = OxmlElement("w:cantSplit")
        tr_pr.append(cant_split)
        if r == 0:
            header = OxmlElement("w:tblHeader")
            tr_pr.append(header)
        for c, text in enumerate(row):
            cell = tr.cells[c]
            cell.width = Cm(widths[c])
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.line_spacing = 1.1
            if r < len(rows) - 1:
                p.paragraph_format.keep_with_next = len(rows) <= 10 or r < 2 or r >= len(rows) - 3
            add_inline(p, text, size=size, bold=True if r == 0 else None)
            if r == 0:
                shade(cell._tc.get_or_add_tcPr(), "E3E7EF")
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(4)
    spacer.paragraph_format.line_spacing = 0.6


def add_code(doc, lines, size=9):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    cell_borders(table)
    cell = table.rows[0].cells[0]
    cell.width = Cm(TEXT_WIDTH_CM)
    shade(cell._tc.get_or_add_tcPr(), "F4F5F7")
    if len(lines) <= 45:
        table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    first = True
    for text in lines:
        p = cell.paragraphs[0] if first else cell.add_paragraph()
        first = False
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        run = p.add_run(text if text else " ")
        set_font(run, name=MONO, size=size)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(4)
    spacer.paragraph_format.line_spacing = 0.6


def add_generated_list(doc, title, instruction, in_toc=True):
    if in_toc:
        doc.add_heading(title, level=1)
    else:
        heading = doc.add_paragraph()
        heading.alignment = WD_ALIGN_PARAGRAPH.LEFT
        heading.paragraph_format.page_break_before = True
        heading.paragraph_format.space_after = Pt(14)
        heading.paragraph_format.keep_with_next = True
        set_font(heading.add_run(title), size=20, bold=True, color=DARK)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    add_field(p, instruction, "Mettre à jour les champs (F9) pour afficher cette liste.")


def render(doc, text, images, repo):
    lines = text.split("\n")
    i = 0
    pending_caption = None
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        if line == "#toc":
            add_generated_list(doc, "Table des matières", 'TOC \\o "1-2" \\h \\z \\u', in_toc=False)
        elif line == "#lof":
            add_generated_list(doc, "Liste des figures", 'TOC \\h \\z \\t "Legende Figure;1"')
        elif line == "#lot":
            add_generated_list(doc, "Liste des tableaux", 'TOC \\h \\z \\t "Legende Tableau;1"')
        elif line.startswith("@include "):
            path = repo / line.split(" ", 1)[1].strip()
            add_code(doc, path.read_text(encoding="utf-8").rstrip("\n").split("\n"), size=8)
        elif line.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i].rstrip())
                i += 1
            add_code(doc, block)
        elif line.startswith("#* ") or line.startswith("# "):
            doc.add_heading(line.split(" ", 1)[1].strip(), level=1)
        elif line.startswith("## "):
            doc.add_heading(line[3:].strip(), level=2)
        elif line.startswith("### "):
            doc.add_heading(line[4:].strip(), level=3)
        elif line.startswith("Table:"):
            pending_caption = line[6:].strip()
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            add_table(doc, rows, pending_caption)
            pending_caption = None
            continue
        elif line.startswith("!["):
            add_figure(doc, images, *parse_figure(line))
        elif line.startswith("- "):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.15
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            add_inline(p, line[2:].strip())
        elif re.match(r"\[\d+\] ", line):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.left_indent = Cm(1.0)
            p.paragraph_format.first_line_indent = Cm(-1.0)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.line_spacing = 1.15
            add_inline(p, line, size=11)
        else:
            p = doc.add_paragraph()
            add_inline(p, line)
        i += 1


def main():
    sources, repo, output = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    images = repo / "docs" / "images"
    doc = Document()
    configure_styles(doc)
    configure_page(doc.sections[0])
    header_footer(doc.sections[0])
    cover(doc)
    for name in ORDER:
        render(doc, (sources / f"{name}.md").read_text(encoding="utf-8"), images, repo)
    settings = doc.settings.element
    update = OxmlElement("w:updateFields")
    update.set(qn("w:val"), "true")
    settings.append(update)
    doc.core_properties.title = f"{PROJECT} — Rapport final"
    doc.core_properties.author = ", ".join(MEMBERS)
    doc.core_properties.language = "fr-FR"
    doc.save(output)
    print("écrit :", output)


if __name__ == "__main__":
    main()
