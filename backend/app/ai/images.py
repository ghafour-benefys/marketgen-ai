"""Visuel d'un post : un fond, puis le texte du contenu posé dessus.

Le texte (marque, accroche, appel à l'action) est toujours dessiné ici, avec Pillow :
un modèle d'image écrit mal, surtout en arabe, et pourrait ajouter des mots que la fiche
produit ne contient pas. Le fond est soit un dégradé aux couleurs tirées du nom de la
marque (aucun service extérieur), soit une image d'ambiance demandée à Cloudflare
Workers AI quand un compte est configuré.
"""

import base64
import hashlib
import io
import logging
import re
from colorsys import hls_to_rgb
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

from app.ai.errors import LLMProviderError
from app.ai.providers import _HTTPStatusError, _translate

logger = logging.getLogger(__name__)

# Dimensions (largeur, hauteur) recommandées par réseau.
SIZES: dict[str, tuple[int, int]] = {
    "instagram": (1080, 1350),
    "facebook": (1200, 630),
    "linkedin": (1200, 627),
    "x": (1200, 675),
    "pinterest": (1000, 1500),
    "tiktok": (1080, 1920),
    "email": (1200, 600),
}
DEFAULT_SIZE = (1080, 1080)

FONT_DIRS = (Path("/usr/share/fonts/truetype/noto"), Path("/usr/share/fonts/opentype/noto"))
LATIN_FONTS = ("NotoSans-Bold.ttf", "NotoSans-Regular.ttf")
ARABIC_FONTS = ("NotoSansArabic-Bold.ttf", "NotoNaskhArabic-Bold.ttf", "NotoSansArabic-Regular.ttf")
_ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
# Émojis et pictogrammes : absents des polices de texte, ils s'afficheraient en carrés.
_PICTOGRAMS = re.compile(
    "[\U0001f000-\U0001faff☀-➿⬀-⯿️‍\U000e0020-\U000e007f]"
)


def size_for(platform: str) -> tuple[int, int]:
    return SIZES.get(platform, DEFAULT_SIZE)


def is_arabic(text: str) -> bool:
    return bool(_ARABIC.search(text))


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", _PICTOGRAMS.sub("", text or "")).strip()


# --------------------------------------------------------------------------- #
# Polices
# --------------------------------------------------------------------------- #
@lru_cache
def _font_path(arabic: bool) -> str | None:
    for name in ARABIC_FONTS if arabic else LATIN_FONTS:
        for directory in FONT_DIRS:
            if (directory / name).exists():
                return str(directory / name)
    return None


@lru_cache(maxsize=256)
def _font(size: int, arabic: bool) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = _font_path(arabic)
    if path is None:  # hors Docker : police intégrée à Pillow (latin seulement)
        return ImageFont.load_default(size)
    layout = ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
    return ImageFont.truetype(path, size, layout_engine=layout)


def _text_options(arabic: bool) -> dict[str, str]:
    """Mise en forme de l'arabe (lettres liées, droite à gauche) : exige libraqm."""
    if arabic and features.check("raqm") and _font_path(True):
        return {"direction": "rtl", "language": "ar"}
    return {}


# --------------------------------------------------------------------------- #
# Fond
# --------------------------------------------------------------------------- #
def _palette(seed: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Deux couleurs stables tirées du nom de la marque."""
    hue = int(hashlib.sha256(seed.encode()).hexdigest()[:6], 16) % 360 / 360

    def color(shift: float, lightness: float, saturation: float) -> tuple[int, int, int]:
        red, green, blue = hls_to_rgb((hue + shift) % 1.0, lightness, saturation)
        return int(red * 255), int(green * 255), int(blue * 255)

    return color(0.0, 0.30, 0.55), color(0.09, 0.16, 0.60)


def _gradient(size: tuple[int, int], seed: str) -> Image.Image:
    start, end = _palette(seed)
    width, height = size
    ramp = Image.linear_gradient("L").resize((width, height))
    image = Image.composite(Image.new("RGB", size, end), Image.new("RGB", size, start), ramp)
    # Deux halos clairs, pour que le fond ne soit pas un simple aplat.
    halo = Image.new("L", size, 0)
    draw = ImageDraw.Draw(halo)
    radius = max(width, height) // 2
    draw.ellipse((-radius // 2, -radius // 2, radius, radius), fill=70)
    draw.ellipse(
        (width - radius, height - radius, width + radius // 2, height + radius // 2), fill=45
    )
    halo = halo.filter(ImageFilter.GaussianBlur(radius // 3))
    return Image.composite(Image.new("RGB", size, (255, 255, 255)), image, halo)


def _cover(picture: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Recadre l'image pour remplir le format, puis l'assombrit pour la lisibilité."""
    width, height = size
    scale = max(width / picture.width, height / picture.height)
    resized = picture.resize(
        (max(width, round(picture.width * scale)), max(height, round(picture.height * scale))),
        Image.Resampling.LANCZOS,
    )
    left, top = (resized.width - width) // 2, (resized.height - height) // 2
    cropped = resized.crop((left, top, left + width, top + height)).convert("RGB")
    shade = Image.linear_gradient("L").resize((width, height)).point(lambda v: 110 + v * 90 // 255)
    return Image.composite(Image.new("RGB", size, (8, 10, 18)), cropped, shade)


# --------------------------------------------------------------------------- #
# Texte
# --------------------------------------------------------------------------- #
def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int, options: dict) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split(" "):
        candidate = f"{current} {word}".strip()
        if not current or draw.textlength(candidate, font=font, **options) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _fit(
    draw: ImageDraw.ImageDraw, text: str, arabic: bool, box: tuple[int, int], sizes: range
) -> tuple[ImageFont.ImageFont, list[str], int]:
    """Plus grande taille de police pour laquelle le texte tient dans la boîte."""
    options = _text_options(arabic)
    max_width, max_height = box
    for size in sizes:
        font = _font(size, arabic)
        lines = _wrap(draw, text, font, max_width, options)
        line_height = round(size * (1.45 if arabic else 1.22))
        fits_width = all(draw.textlength(line, font=font, **options) <= max_width for line in lines)
        if fits_width and line_height * len(lines) <= max_height:
            return font, lines, line_height
    # Texte trop long même en petit : on coupe proprement plutôt que de déborder.
    while len(lines) * line_height > max_height and len(lines) > 1:
        lines.pop()
        lines[-1] = lines[-1].rstrip(" .,;:!?،") + "…"
    return font, lines, line_height


def _draw_lines(draw, lines, font, arabic, *, x_left, x_right, top, line_height, fill) -> int:
    options = _text_options(arabic)
    for index, line in enumerate(lines):
        width = draw.textlength(line, font=font, **options)
        x = x_right - width if arabic else x_left
        draw.text((x, top + index * line_height), line, font=font, fill=fill, **options)
    return top + len(lines) * line_height


def render_post_image(
    *,
    hook: str,
    cta: str | None,
    brand_name: str,
    platform: str,
    background: bytes | None = None,
) -> bytes:
    """PNG du visuel. `background` : image d'ambiance (octets) ou None pour le dégradé."""
    size = width, height = size_for(platform)
    canvas: Image.Image | None = None
    if background:
        try:
            canvas = _cover(Image.open(io.BytesIO(background)), size)
        except Exception:
            logger.warning("Fond d'image illisible : dégradé de marque utilisé à la place")
    if canvas is None:
        canvas = _gradient(size, brand_name or "MarketGen")
    draw = ImageDraw.Draw(canvas)

    hook, cta, brand_name = clean_text(hook), clean_text(cta or ""), clean_text(brand_name)
    margin = round(min(width, height) * 0.08)
    x_left, x_right = margin, width - margin
    unit = min(width, height)

    # Nom de la marque, en haut.
    brand_arabic = is_arabic(brand_name)
    brand_font = _font(round(unit * 0.042), brand_arabic)
    brand_bottom = _draw_lines(
        draw, [brand_name] if brand_name else [], brand_font, brand_arabic,
        x_left=x_left, x_right=x_right, top=margin, line_height=round(unit * 0.06),
        fill=(255, 255, 255),
    )  # fmt: skip
    rule_top = brand_bottom + round(unit * 0.012)
    rule_width = round(unit * 0.09)
    rule_left = x_right - rule_width if brand_arabic else x_left
    draw.rectangle(
        (rule_left, rule_top, rule_left + rule_width, rule_top + max(4, unit // 180)),
        fill=(255, 255, 255),
    )

    # Appel à l'action, en bas, dans une pastille.
    cta_top = height - margin
    if cta:
        cta_arabic = is_arabic(cta)
        cta_font, cta_lines, cta_height = _fit(
            draw, cta, cta_arabic, (width - 2 * margin - round(unit * 0.08), round(unit * 0.14)),
            range(round(unit * 0.04), round(unit * 0.024), -2),
        )  # fmt: skip
        options = _text_options(cta_arabic)
        text_width = max(draw.textlength(line, font=cta_font, **options) for line in cta_lines)
        pad_x, pad_y = round(unit * 0.04), round(unit * 0.022)
        pill_width = round(text_width) + 2 * pad_x
        pill_height = cta_height * len(cta_lines) + 2 * pad_y
        cta_top = height - margin - pill_height
        pill_left = x_right - pill_width if cta_arabic else x_left
        draw.rounded_rectangle(
            (pill_left, cta_top, pill_left + pill_width, cta_top + pill_height),
            radius=min(pill_height // 2, round(unit * 0.05)),
            fill=(255, 255, 255),
        )
        _draw_lines(
            draw, cta_lines, cta_font, cta_arabic,
            x_left=pill_left + pad_x, x_right=pill_left + pill_width - pad_x,
            top=cta_top + pad_y - round(cta_height * 0.08), line_height=cta_height,
            fill=(20, 22, 34),
        )  # fmt: skip

    # Accroche, centrée verticalement dans l'espace restant.
    hook_arabic = is_arabic(hook)
    area_top = rule_top + round(unit * 0.06)
    area_height = max(unit // 6, cta_top - round(unit * 0.06) - area_top)
    hook_font, hook_lines, hook_height = _fit(
        draw, hook, hook_arabic, (width - 2 * margin, area_height),
        range(round(unit * 0.105), round(unit * 0.034), -3),
    )  # fmt: skip
    hook_top = area_top + (area_height - hook_height * len(hook_lines)) // 2
    shadow = Image.new("RGBA", size, (0, 0, 0, 0))
    _draw_lines(
        ImageDraw.Draw(shadow), hook_lines, hook_font, hook_arabic,
        x_left=x_left + 3, x_right=x_right + 3, top=hook_top + 4, line_height=hook_height,
        fill=(0, 0, 0, 150),
    )  # fmt: skip
    shadow = shadow.filter(ImageFilter.GaussianBlur(6))
    canvas.paste(shadow, (0, 0), shadow)
    _draw_lines(
        ImageDraw.Draw(canvas), hook_lines, hook_font, hook_arabic,
        x_left=x_left, x_right=x_right, top=hook_top, line_height=hook_height,
        fill=(255, 255, 255),
    )  # fmt: skip

    output = io.BytesIO()
    canvas.save(output, format="PNG", optimize=True)
    return output.getvalue()


# --------------------------------------------------------------------------- #
# Fond d'ambiance par IA (Cloudflare Workers AI)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class BackgroundResult:
    data: bytes
    provider: str
    model: str


def background_prompt(sector: str, product_name: str, product_description: str) -> str:
    """Demande d'une image d'ambiance sans aucun texte : le texte est posé ensuite."""
    parts = (product_name, product_description)
    subject = ", ".join(part.strip() for part in parts if part.strip())
    theme = sector.strip() or "produit de marque"
    return (
        f"Professional advertising background photograph for a brand in this sector: {theme}. "
        f"Mood and subject inspired by: {subject or theme}. "
        "Soft natural light, elegant minimal composition, shallow depth of field, large empty "
        "area for a headline. Absolutely no text, no letters, no numbers, no logo, no label, "
        "no watermark, no people's faces."
    )[:2000]


class CloudflareImageProvider:
    """Modèle texte-vers-image de Cloudflare Workers AI (offre gratuite quotidienne)."""

    name = "cloudflare"
    label = "Cloudflare Workers AI"

    def __init__(
        self,
        *,
        account_id: str,
        api_token: str,
        model: str,
        steps: int = 4,
        timeout: float = 40.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.steps = steps
        self._client = httpx.AsyncClient(
            base_url=f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run",
            headers={"Authorization": f"Bearer {api_token}"},
            timeout=httpx.Timeout(timeout, connect=10.0),
            transport=transport,
        )

    async def generate(self, prompt: str) -> BackgroundResult:
        try:
            response = await self._client.post(
                f"/{self.model}", json={"prompt": prompt, "steps": self.steps}
            )
            if response.status_code >= 400:
                raise _HTTPStatusError(
                    response.status_code, response.text[:400], response.headers.get("retry-after")
                )
            if response.headers.get("content-type", "").startswith("image/"):
                return BackgroundResult(response.content, self.name, self.model)
            payload = response.json()
        except Exception as error:
            logger.warning(
                "Appel %s en échec (%s, modèle %s) : %s",
                self.label, type(error).__name__, self.model, str(error)[:300],
            )  # fmt: skip
            raise _translate(
                error, self.model, self.label, "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_IMAGE_MODEL"
            ) from error

        result = payload.get("result") if isinstance(payload.get("result"), dict) else payload
        encoded = result.get("image") if isinstance(result, dict) else None
        if not encoded:
            raise LLMProviderError(f"{self.label} n'a renvoyé aucune image. Réessayez.")
        try:
            return BackgroundResult(base64.b64decode(encoded), self.name, self.model)
        except ValueError as error:
            raise LLMProviderError(f"{self.label} a renvoyé une image illisible.") from error


def build_image_provider(settings) -> CloudflareImageProvider | None:
    """None tant que le compte Cloudflare n'est pas renseigné dans .env."""
    if not (settings.cloudflare_account_id and settings.cloudflare_api_token):
        return None
    return CloudflareImageProvider(
        account_id=settings.cloudflare_account_id,
        api_token=settings.cloudflare_api_token,
        model=settings.cloudflare_image_model,
        steps=settings.cloudflare_image_steps,
        timeout=settings.image_timeout_seconds,
    )


@lru_cache
def _cached_provider() -> CloudflareImageProvider | None:
    from app.core.config import get_settings

    return build_image_provider(get_settings())


def get_image_provider() -> CloudflareImageProvider | None:
    return _cached_provider()

