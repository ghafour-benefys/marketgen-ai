"""M6. Conseils éditoriaux produits à partir des résultats de la grille M5."""

from textwrap import shorten

from app.ai.rules import PlatformRules, get_rules
from app.modules.content.schemas import QualityCriterionRead, QualityScoreRead, RecommendationRead


def _format_advice(rules: PlatformRules, observation: str) -> str:
    """Ne rappeler que les contraintes signalées, en reprenant les bornes du réseau."""
    targets = []
    if "longueur" in observation:
        if rules.post_max_chars:
            targets.append(
                f"au maximum {rules.post_max_chars} caractères au total, hashtags compris"
            )
        else:
            targets.append(
                f"au maximum {rules.hook_max_chars} caractères pour l’accroche et "
                f"{rules.body_max_chars} pour le corps"
            )
    if "hashtags" in observation:
        tags = rules.hashtags
        targets.append(f"{tags.min} à {tags.max} hashtags" if tags.max else "aucun hashtag")
    if "emojis" in observation:
        targets.append(f"{rules.emojis.min} à {rules.emojis.max} emojis")
    if rules.email_subject_max_chars and ("objet" in observation or "longueur" in observation):
        targets.append(
            f"un objet de {rules.email_subject_max_chars} caractères maximum "
            f"et un aperçu de {rules.email_preview_max_chars} maximum"
        )
    if rules.script_scenes and "scènes" in observation:
        targets.append(f"{rules.script_scenes.min} à {rules.script_scenes.max} scènes")
    if rules.keywords and ("titre" in observation or "mots-clés" in observation):
        targets.append(
            f"un titre descriptif et {rules.keywords.min} à {rules.keywords.max} mots-clés"
        )
    if targets:
        return f"Pour le format {rules.label}, prévoyez " + ", ".join(targets) + "."
    return (
        f"Adaptez le rythme au format {rules.label} en visant "
        f"{rules.body_target_chars} caractères pour le corps du texte."
    )


def _action(criterion: QualityCriterionRead, rules: PlatformRules) -> str:
    observation = criterion.rule_comment
    if criterion.key == "clarity":
        limit = min(125, rules.hook_max_chars)
        return (
            f"Présentez une seule idée dans une accroche de {limit} caractères maximum, "
            "puis développez-la sans répéter l’accroche."
        )
    if criterion.key == "audience":
        if "Public peu renseigné" in observation:
            return (
                "Précisez un besoin du public dans le brief. En attendant, "
                "décrivez un usage confirmé sans supposer le profil du lecteur."
            )
        return "Reliez un besoin du public à un bénéfice vérifiable, dans la langue du texte."
    if criterion.key == "brand":
        if "Charte lexicale absente" in observation:
            return (
                "Gardez le ton de la marque et renseignez les mots à privilégier "
                "et à éviter dans le profil de marque."
            )
        if "Expression à éviter" in observation:
            return "Remplacez l’expression signalée par une formulation conforme à la charte."
        return "Reprenez le ton et une expression recommandée dans le profil de marque."
    if criterion.key == "cta":
        return (
            "Terminez par un seul verbe d’action suivi d’un complément qui précise "
            "la prochaine étape."
        )
    if criterion.key == "readability":
        return (
            "Séparez les idées en paragraphes courts et visez 20 mots par phrase en moyenne. "
            "Vérifiez les mots qui mélangent plusieurs alphabets."
        )
    return _format_advice(rules, observation)


def build_recommendations(score: QualityScoreRead, platform: str) -> list[RecommendationRead]:
    """Une action par critère sous 60 %, du plus faible au plus fort en proportion."""
    rules = get_rules(platform)
    advice = []
    for criterion in sorted(score.criteria, key=lambda item: item.score / item.max):
        ratio = criterion.score / criterion.max
        if ratio >= 0.6:
            break
        action = _action(criterion, rules)
        reason = (criterion.ai_comment or "").strip() or criterion.rule_comment
        message = f"{action} {shorten(reason, width=165, placeholder='…')}".strip()
        advice.append(
            RecommendationRead(
                category=criterion.key,
                severity="high" if ratio < 0.4 else "medium",
                message=message,
            )
        )
    return advice
