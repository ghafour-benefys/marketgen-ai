"""Vérification après génération : affirmations absentes de la fiche produit.

Le modèle reçoit l'interdiction d'inventer des faits (voir prompts/_facts_rules.j2),
mais rien ne garantit qu'il la respecte. Ce module relit donc chaque texte et relève,
quel que soit le fournisseur qui l'a écrit, ce qui ne figure pas dans la fiche produit
ni dans le profil de marque : ingrédients, lieux de vente, certifications, promotions,
promesses médicales et chiffres. Le résultat est affiché sous la variante, avec la
mention « À vérifier avant publication ».

Méthode : un lexique de notions sensibles (en français, anglais, arabe et darija).
Une notion relevée dans le texte est signalée si aucune de ses formes n'apparaît dans
les données saisies par l'utilisateur. Un chiffre est signalé s'il n'y figure pas.
C'est un filet de sécurité, pas une preuve : un ingrédient absent du lexique ou un
nombre écrit en toutes lettres passent au travers. La relecture humaine reste nécessaire.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

CATEGORY_LABELS = {
    "ingredients": "Ingrédients ou composition",
    "sales": "Lieux de vente et livraison",
    "health": "Promesses médicales ou d'efficacité",
    "certification": "Certifications, labels et récompenses",
    "offer": "Promotions et garanties",
    "price": "Devise du prix",
    "numbers": "Chiffres",
}

# Une ligne = une notion ; ses formes sont séparées par « | ». Une forme est un début
# de mot (« pharmaci » couvre pharmacie, pharmacies, pharmacien) ; terminée par « = »,
# elle doit être le mot entier. Une forme peut compter plusieurs mots.
_LEXICON: dict[str, tuple[str, ...]] = {
    "health": (
        "cliniqu|clinical|clinic=|سريري|كلينيك",
        "prouv|proven|preuve|proof=|مثبت|اثبت|مجرب",
        "testé=|testée=|testés=|testées=|tested|laboratoire|laboratory|labo=|lab=|مختبر",
        "dermatolog|dermato=|جلدية|ديرماتولوج",
        "guéri|cure=|cures=|heal|شفاء|يشفي|تشفي|كيشفي|علاج|يعالج|تعالج|كيعالج|كيداوي|دواء",
        "soigne la|soigne le|soigne les|soigne l|soigne votre|soigne vos|soignent=|soigner=",
        "traite=|traitent=|traitement|treat=|treats=|treatment",
        "médical|médicin|médecin|medical|medicine|docteur|doctor|طبي=|طبية=|طبيا|طبيب|اطباء|دكتور",
        "scientifi|science|علمي|علميا",
        "thérap|therap",
        "effets secondaires|effet secondaire|side effect|اعراض جانبية",
        "hypoallergéni|hypoallergeni|allergi|حساسية",
        "eczéma|eczema|acné|acne|psoriasis|اكزيما|حب الشباب|maladie|disease|مرض=|امراض",
        "anti âge|anti age|anti aging|anti rides|antirides|wrinkle|ride=|rides=|تجاعيد|شيخوخة",
        "miracle|miracul|معجزة|سحري",
        "recommandé par|recommandée par|recommended by|ينصح به",
    ),
    "certification": (
        "bio=|bios=|biologique|organic|عضوي|بيو=",
        "certifi|معتمد|شهادة|مرخص",
        "label=|labels=|labellis|ecocert|cosmos=|iso=|onssa|fda=",
        "halal|حلال",
        "vegan|végan|نباتي",
        "cruelty",
        "aop=|igp=",
        "récompens|award|médaille|medal|جائزة",
        "approuv|approved|agréé=|agréée=|agréés=|agréées=",
    ),
    "sales": (
        "pharmaci|pharmacy|صيدلي|فارماسي",
        "parapharmac|بارافارماسي",
        "boutique|magasin|store=|stores=|shop=|shops=|متجر|محل=|محلات|حانوت",
        "supermarché|hypermarché|supermarket|grande surface|grandes surfaces|سوبرماركت",
        "marjane|مرجان|carrefour|كارفور",
        "en ligne|online|site web|website|e shop|اونلاين|الموقع",
        "amazon|jumia|جوميا",
        "livraison|delivery|shipping|توصيل|ليفريزون",
        "point de vente|points de vente|revendeur|retailer|stockist|نقاط البيع",
    ),
    "offer": (
        "gratuit|free=|مجان|فابور|offert=|offerte=|offerts=|offertes=",
        "promo|réduction|remise|discount|solde=|soldes=|sale=|تخفيض|خصم|بروموسيون",
        "rembours|refund|money back|استرجاع",
        "édition limitée|limited edition|stock limité|limited stock",
        "garanti|guarantee|ضمان|مضمون",
    ),
    "price": (
        "usd=|dollar|دولار",
        "eur=|euro=|euros=|اورو|يورو",
        "mad=|dh=|dhs=|dirham|درهم",
    ),
    "ingredients": (
        "nutriment|nutrient|مغذيات",
        "vitamin|فيتامين",
        "oméga|omega|اوميغا",
        "hyaluroni|هيالورونيك",
        "rétinol|retinol|ريتينول",
        "collagèn|collagen|كولاجين",
        "aloe|الوفيرا|صبار",
        "argan|ارغان|اركان",
        "karité|shea|كاريتي|الشيا",
        "antioxyd|antioxid|اكسدة",
        "kératin|keratin|كيراتين",
        "glycérin|glycerin|جليسرين",
        "niacinamide|نياسيناميد",
        "caféine|caffeine|كافيين",
        "protéin|protein|بروتين",
        "probioti",
        "minéraux|minéral|mineral|معادن",
        "zinc|زنك",
        "paraben|بارابين",
        "sulfate|سلفات",
        "silicone|سيليكون",
        "miel|honey|عسل",
        "figue de barbarie|prickly pear|التين الشوكي",
        "nigelle|black seed|الحبة السوداء",
        "ghassoul|rhassoul|غاسول",
        "amande|almond|لوز",
        "olive|زيتون",
        "coco=|coconut|جوز الهند",
        "jojoba|جوجوبا",
        "avocat=|avocado",
        "thé vert|green tea",
        "safran|saffron|زعفران",
        "peptide|céramide|ceramide|squalan",
        "acide=|acides=|acid=|acids=|حمض",
        "extrait|extract|مستخلص",
        "huile=|huiles=|oil=|oils=|زيت=|زيوت",
        "beurre|butter|زبدة",
        "alcool|alcohol|كحول",
    ),
}

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_ARABIC_LETTERS = str.maketrans({"ى": "ي", "ة": "ه", "ـ": None})
# Un mot : lettres et chiffres, avec leurs accents et voyelles brèves décomposés.
_TOKEN = re.compile(r"(?:[^\W_]|[\u0300-\u036f\u064b-\u065f\u0670])+")
# Préfixes collés au mot en arabe et en darija (و، ف، ب، ل، ك، ال، د…).
_ARABIC_PREFIX = "(?:و|ف)?(?:ب|ل|ك|د)?(?:ال|ل)?"
_NUMBER = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)*(?:\s?[%٪])?")
# Chiffres qui ne sont pas des affirmations : emojis « 1️⃣ » et numéros de liste « 1. ».
_KEYCAP = re.compile(r"\d️?⃣")
_LIST_NUMBER = re.compile(r"(?m)^\s*\d{1,2}\s?[.)\-:]\s")


# Numéro en tête d'une scène de script vidéo : « Scène 1 : », « المشهد 2: », « 3. ».
_SCENE_NUMBER = re.compile(r"^\s*(?:[^\W\d_]+\s*)?[\d٠-٩]{1,2}\s*[:.)\-–—]\s*")


def scene_text(scene: str) -> str:
    """Scène sans son numéro d'ordre, qui n'est pas une affirmation."""
    return _SCENE_NUMBER.sub("", scene)


def _fold(text: str) -> str:
    """Minuscules, sans accents ni voyelles brèves arabes ; variantes de lettres unifiées."""
    decomposed = unicodedata.normalize("NFKD", text.translate(_ARABIC_DIGITS))
    stripped = "".join(char for char in decomposed if not unicodedata.combining(char))
    return stripped.lower().translate(_ARABIC_LETTERS)


def _is_arabic(text: str) -> bool:
    return any("؀" <= char <= "ۿ" for char in text)


def _pattern(form: str) -> str:
    exact = form.endswith("=")
    words = _TOKEN.findall(_fold(form.rstrip("=")))
    body = " ".join(re.escape(word) for word in words)
    prefix = _ARABIC_PREFIX if _is_arabic(body) else ""
    return rf"(?:(?<=\s)|^){prefix}{body}" + (r"(?=\s|$)" if exact else "")


@dataclass(frozen=True)
class _Concept:
    category: str
    regex: re.Pattern[str]


_CONCEPTS = [
    _Concept(category, re.compile("|".join(_pattern(form) for form in line.split("|"))))
    for category, lines in _LEXICON.items()
    for line in lines
]


class _Words:
    """Texte découpé en mots repliés, avec de quoi retrouver les mots d'origine."""

    def __init__(self, text: str) -> None:
        self.original = _TOKEN.findall(text)
        folded = [_fold(word) for word in self.original]
        self.text = " ".join(folded)
        self.starts: list[int] = []
        position = 0
        for word in folded:
            self.starts.append(position)
            position += len(word) + 1

    def quote(self, start: int, end: int) -> str:
        """Mots d'origine couverts par l'intervalle [start, end[ du texte replié."""
        covered = [
            word
            for word, word_start, folded_length in zip(
                self.original, self.starts, map(len, self.text.split(" ")), strict=False
            )
            if word_start < end and word_start + folded_length > start
        ]
        return " ".join(covered)


def _numbers(text: str) -> dict[str, str]:
    """Valeur normalisée -> écriture d'origine, pour chaque nombre du texte."""
    cleaned = _LIST_NUMBER.sub(" ", _KEYCAP.sub(" ", text.translate(_ARABIC_DIGITS)))
    found: dict[str, str] = {}
    for match in _NUMBER.finditer(cleaned):
        written = match.group(0).strip()
        digits = written.rstrip("%٪ ").replace(",", ".")
        if digits.count(".") > 1:  # 1.299.000 : séparateurs de milliers
            digits = digits.replace(".", "")
        try:
            value = f"{float(digits):g}"
        except ValueError:
            continue
        found.setdefault(value, re.sub(r"\s", "", written).replace("٪", "%"))
    return found


@dataclass(frozen=True)
class FactSource:
    """Ce que l'utilisateur a réellement saisi : la seule source de faits admise."""

    text: str
    numbers: frozenset[str]


def _flatten(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, dict):
        return [item for nested in value.values() for item in _flatten(nested)]
    if isinstance(value, list | tuple | set):
        return [item for nested in value for item in _flatten(nested)]
    return [str(value)]


# Champs qui décrivent des faits. Le ton, les langues, les mots à éviter et le
# Brand Brief (rédigé par un modèle) n'en font pas partie.
_BRAND_FIELDS = ("name", "sector", "description", "words_to_use")
_PRODUCT_FIELDS = ("name", "description", "benefits", "ingredients", "sales_points", "price")


def build_source(
    brand: dict[str, Any], products: list[dict[str, Any]], instructions: str | None = None
) -> FactSource:
    parts = _flatten([brand.get(name) for name in _BRAND_FIELDS])
    for product in products:
        parts += _flatten([product.get(name) for name in _PRODUCT_FIELDS])
    parts += _flatten(instructions)
    raw = "\n".join(parts)
    return FactSource(text=_Words(raw).text, numbers=frozenset(_numbers(raw)))


@dataclass(frozen=True)
class FactCheck:
    category: str
    label: str
    terms: list[str]


def unsupported_claims(texts: list[str | None], source: FactSource) -> list[FactCheck]:
    """Affirmations du texte généré qui ne s'appuient sur rien dans `source`."""
    raw = "\n".join(text for text in texts if text)
    words = _Words(raw)
    found: dict[str, dict[str, None]] = {}
    for concept in _CONCEPTS:
        matches = list(concept.regex.finditer(words.text))
        if not matches or concept.regex.search(source.text):
            continue
        for match in matches:
            term = words.quote(match.start(), match.end())
            found.setdefault(concept.category, {}).setdefault(term.lower(), None)
    for value, written in _numbers(raw).items():
        if value not in source.numbers:
            found.setdefault("numbers", {}).setdefault(written, None)
    return [
        FactCheck(category=category, label=label, terms=list(found[category]))
        for category, label in CATEGORY_LABELS.items()
        if category in found
    ]
