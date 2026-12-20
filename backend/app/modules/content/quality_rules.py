"""M5 : contrôles mesurables, chacun noté entre 0 et 1 avant pondération."""

import re

from app.ai.facts import _fold
from app.ai.rules import PlatformRules, get_rules, length_violations, script_problems
from app.modules.content.schemas import VersionRead

RuleResult = tuple[float, str]


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", _fold(text))


_ACTIONS = set(_words("""
    achetez acheter achète commandez commander commande découvrez découvrir découvre
    essayez essayer essaie testez tester teste réservez réserver réserve visitez visiter
    rejoignez rejoindre inscrivez inscrire partagez partage cliquez cliquer clique
    contactez contacter écrivez écris lisez lire profitez profite téléchargez télécharge
    choisissez choisis donnez dites suivez abonnez explorez trouvez regardez laissez
    shop buy order discover try get visit join book reserve share click contact subscribe
    download learn read find explore follow sign send tell leave watch choose start comment
    اشتر اشتري اشتروا اطلب اطلبي اطلبوا احجز احجزي اكتشف اكتشفي اكتشفوا جرب جربي جربوا
    تابع تابعينا تابعنا شارك شاركي شاركونا تواصل تواصلي اتصل زور زوري زوروا سجل سجلي
    شري شريو شوفي شوف شوفو خد خدي دير ديري خلي خليو سول سولينا صيفط صيفطي
    chri chriw jreb jrebi jarrab chouf chof chofi dir diri sift sifti khod khodi
"""))

# Une émoticône avec couleur de peau ou assemblée par un caractère de liaison compte une fois.
_EMOJI = re.compile(
    r"[🇦-🇿]{2}|[0-9#*]\ufe0f?\u20e3|"
    r"[\U0001f300-\U0001faff\u2600-\u27bf][\ufe0f🏻-🏿]*"
    r"(?:\u200d[\U0001f300-\U0001faff\u2600-\u27bf][\ufe0f🏻-🏿]*)*"
)
_STOP_WORDS = set(
    _words("des les une avec dans pour sur est aux par que and the for with من في على")
)


def _audience(words: set[str], context: dict) -> RuleResult:
    audience = context.get("audience") or {}
    interests = [*audience.get("interests", []), *audience.get("needs", [])]
    terms = set(_words(" ".join(interests or [audience.get("label", "")]))) - _STOP_WORDS
    terms = {term for term in terms if len(term) >= 3}
    if not terms:
        return 0.5, "Public peu renseigné, note neutre."
    matches = len(terms & words)
    if not matches and not _same_script(terms, words):
        return 0.5, "Public et texte dans des alphabets différents, note neutre."
    # Un texte court peut répondre à un besoin sans citer tous les centres d'intérêt.
    expected = min(2, len(terms))
    return min(1.0, matches / expected), f"Termes du public retrouvés : {matches}."


def _same_script(reference: set[str], words: set[str]) -> bool:
    target, text = " ".join(reference), " ".join(words)
    return any(
        re.search(alphabet, target) and re.search(alphabet, text)
        for alphabet in (r"[a-z]", r"[\u0600-\u06ff]")
    )


def _brand(text: str, context: dict) -> RuleResult:
    brand = context.get("brand") or {}
    brief = context.get("brand_brief") or {}
    avoid = [*brand.get("words_to_avoid", []), *brief.get("vocabulary_to_avoid", [])]
    use = [*brand.get("words_to_use", []), *brief.get("vocabulary_to_use", [])]
    if not use and not avoid:
        return 0.5, "Charte lexicale absente, note neutre."
    # Les expressions restent entières : « bio » ne doit pas pénaliser « biographie ».
    folded = " " + " ".join(_words(text)) + " "
    for term in avoid:
        phrase = " ".join(_words(term))
        if phrase and f" {phrase} " in folded:
            return 0.0, f"Expression à éviter repérée : « {term[:60]} »."
    if not use:
        return 1.0, "Aucune expression interdite repérée."
    for term in use:
        phrase = " ".join(_words(term))
        if phrase and f" {phrase} " in folded:
            return 1.0, "Vocabulaire de marque présent, aucun terme interdit repéré."
    return 0.5, "Aucune expression conseillée retrouvée dans le texte."


def _cta(cta: str) -> RuleResult:
    words = _words(cta)
    if not words:
        return 0.0, "Appel à l’action absent."
    if words[0] not in _ACTIONS:
        return 0.25, "Aucun verbe d’action reconnu en début d’appel."
    if len(words) == 1:
        return 0.5, "Verbe d’action sans complément."
    return 1.0, "Verbe d’action suivi d’un complément."


def _readability(version: VersionRead) -> RuleResult:
    text = "\n".join([version.body, *(version.video_script or [])])
    sentences = [len(_words(part)) for part in re.split(r"[.!?؟؛…\n]+", text)]
    lengths = [count for count in sentences if count]
    mean = sum(lengths) / len(lengths)
    longest = max(len(_words(line)) for line in text.splitlines())
    mixed = len(script_problems(version))
    score = sum((mean <= 20, longest <= 60, not mixed)) / 3
    return score, (
        f"{mean:.1f} mots par phrase, paragraphe maximal de {longest} mots, "
        f"{mixed} mot(s) à alphabets mélangés."
    )


def _platform(version: VersionRead, rules: PlatformRules, text: str) -> RuleResult:
    tags = len({tag.casefold() for tag in version.hashtags if tag.strip()})
    emojis = len(_EMOJI.findall(text))
    checks = {
        "longueur": not length_violations(version, rules),
        "hashtags": rules.hashtags.min <= tags <= rules.hashtags.max,
        "emojis": rules.emojis.min <= emojis <= rules.emojis.max,
    }
    if rules.email_subject_max_chars:
        checks["objet et aperçu"] = all(
            (field or "").strip() for field in [version.email_subject, version.email_preview]
        )
    if rules.script_scenes:
        count = sum(bool(scene.strip()) for scene in version.video_script or [])
        checks["nombre de scènes"] = rules.script_scenes.min <= count <= rules.script_scenes.max
    if rules.keywords:
        count = len({word.casefold() for word in version.keywords if word.strip()})
        checks["titre"] = bool((version.pin_title or "").strip())
        checks["mots-clés"] = rules.keywords.min <= count <= rules.keywords.max
    issues = [key for key, valid in checks.items() if not valid]
    if issues:
        return sum(checks.values()) / len(checks), "Hors format : " + ", ".join(issues) + "."
    return 1.0, f"Format {rules.label} respecté."


def evaluate_rules(version: VersionRead, platform: str, context: dict) -> dict[str, RuleResult]:
    """Applique les mêmes contrôles aux textes créés, retouchés ou régénérés."""
    rules = get_rules(platform)
    body_words = _words(version.body)
    if not body_words:
        return {
            key: (0.0, "Texte principal absent.")
            for key in ("clarity", "audience", "brand", "cta", "readability", "platform")
        }
    text = "\n".join(
        [
            version.hook,
            version.body,
            version.cta,
            version.pin_title or "",
            version.email_subject or "",
            version.email_preview or "",
            *(version.video_script or []),
        ]
    )
    hook = version.hook.strip()
    hook_words = _words(hook)
    limit = min(125, rules.hook_max_chars)
    if not hook_words:
        clarity = (0.0, "Accroche absente.")
    elif len(hook) > limit:
        clarity = (0.5, f"Accroche de {len(hook)} caractères pour {limit} attendus au maximum.")
    elif hook_words == body_words:
        clarity = (0.5, "Le texte répète uniquement l’accroche.")
    else:
        clarity = (1.0, "Accroche concise et distincte du texte principal.")
    return {
        "clarity": clarity,
        "audience": _audience(set(_words(text)), context),
        "brand": _brand(text + "\n" + " ".join(version.hashtags + version.keywords), context),
        "cta": _cta(version.cta),
        "readability": _readability(version),
        "platform": _platform(version, rules, text),
    }
