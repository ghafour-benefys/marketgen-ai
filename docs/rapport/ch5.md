# Chapitre 5 — Réalisation

Ce chapitre présente l'application telle qu'elle existe : les outils employés, l'organisation du code, chaque écran, puis quelques extraits de code commentés. Toutes les captures ont été prises le 24 décembre 2026 dans l'application en fonctionnement, avec la marque de démonstration « Éclat Atlas ».

## 5.1 Environnement et outils

Le tableau 5.1 présente les outils employés. Leur documentation officielle figure en bibliographie [31] à [41].

Table: Tableau 5.1 — Outils et technologies utilisés

| Domaine | Outil | Rôle dans le projet |
|---|---|---|
| Langage | Python 3.11 | Langage unique, de l'interface aux tests |
| API | FastAPI, Pydantic 2 | Routes asynchrones, validation des entrées et des sorties |
| Données | PostgreSQL 16, SQLAlchemy 2, Alembic | Stockage, accès asynchrone, migrations |
| Interface | Streamlit 1.67 | Pages, formulaires, session |
| IA | Groq, Google Gemini, OpenRouter | Fournisseurs de modèles de langage |
| Prompts | Jinja2, YAML | Gabarits versionnés, règles des plateformes |
| Médias | Pillow, fpdf2 | Visuels des posts, export PDF |
| Sécurité | Argon2, JWT | Hachage des mots de passe, jetons de session |
| Tests | pytest, ruff | Tests automatisés, analyse statique |
| Déploiement | Docker Compose | Lancement des trois services |
| Gestion de version | Git, GitHub | Historique et travail en commun |
| Modélisation | PlantUML | Diagrammes du rapport |

Le choix d'un seul langage a compté. Toute l'équipe pouvait lire et modifier n'importe quelle partie du code. Streamlit a remplacé React, envisagé au départ, pour consacrer le temps disponible à la couche IA plutôt qu'à l'interface ; l'API reste indépendante de ce choix.

Les modèles utilisés sont ceux des offres gratuites des fournisseurs. Leurs noms ne sont pas écrits dans le code : ils se règlent dans le fichier de configuration.

## 5.2 Structure du code

Le dépôt est organisé en trois dossiers principaux.

```
marketgen-ai/
├── backend/
│   ├── app/
│   │   ├── core/        configuration, base de données, sécurité
│   │   ├── ai/          passerelle, fournisseurs, quotas, prompts
│   │   └── modules/     auth, brands, content, calendar, social
│   ├── alembic/         14 migrations
│   ├── scripts/         seed_demo.py, eval_briefs.py
│   └── tests/           280 tests
├── streamlit_app/
│   ├── pages/           8 pages
│   ├── ui/              thème, composants, carte de contenu
│   └── api_client.py    appels HTTP vers l'API
└── docs/                rapport, images, guide technique
```

Le dossier `backend` contient l'API. Le dossier `streamlit_app` contient l'interface, dont le fichier `api_client.py` regroupe tous les appels à l'API : aucune page n'accède directement à la base. Le dossier `docs` contient les livrables et les images.

Le module `content` est le plus important. Il regroupe les briefs, la génération, le score (`quality.py`, `quality_rules.py`), les recommandations, l'optimisation, les visuels et l'export.

## 5.3 Présentation des écrans

### 5.3.1 Connexion et inscription

L'écran d'accueil (figure 5.1) présente le produit à gauche et le formulaire à droite. Deux onglets séparent la connexion de l'inscription. À l'inscription, un code à six chiffres est envoyé par e-mail ; tant que l'adresse n'est pas vérifiée, les fonctions d'IA restent fermées.

![Figure 5.1 — Écran de connexion](screens/01-connexion.png){w=14.2}

### 5.3.2 Accueil

Après connexion, la page d'accueil (figure 5.2) affiche trois compteurs : marques, produits et contenus générés. Deux raccourcis mènent à la configuration de la marque et au Studio. La barre latérale, commune à toutes les pages, indique la marque active et donne accès à la navigation.

![Figure 5.2 — Page d'accueil](screens/02-accueil.png){w=14.2}

### 5.3.3 Marques

La page Marques (figure 5.3) regroupe tout ce qui décrit l'entreprise : la marque, ses produits et ses audiences. Une nouvelle marque se crée avec un assistant en plusieurs étapes. Chaque produit porte ses bénéfices, ses ingrédients, ses points de vente et son prix ; ces données servent ensuite au contrôle des faits.

![Figure 5.3 — Page Marques](screens/03-marques.png){w=14.2}

Le bouton « Analyser mon profil » lance la rédaction du Brand Brief (figure 5.4). Le résultat s'affiche sous la marque : style, consignes de ton, mots à utiliser et à éviter, stratégies de contenu. Dans le scénario, cet appel a duré 1,3 seconde.

![Figure 5.4 — Brand Brief rédigé par l'IA](screens/04-brand-brief.png){w=14.2}

### 5.3.4 Studio

Le Studio est l'écran central. Sa partie haute (figure 5.5) est le formulaire du brief : marque, produit, sujet, un ou plusieurs réseaux, ton et langue. Des options avancées permettent de choisir l'audience, l'objectif et le type de contenu.

![Figure 5.5 — Studio : saisie du brief](screens/05-studio-brief.png){w=14.2}

Les résultats s'affichent juste en dessous (figure 5.6), dans un onglet par réseau. Chaque variante est présentée dans une carte : son angle, son numéro de version, l'accroche, le texte, l'appel à l'action, les hashtags et un compteur de caractères. L'encadré rouge signale les éléments à vérifier. Le score figure sous le texte, suivi des recommandations et des actions : copier, régénérer, modifier, mots-clés, image, planifier, exporter, historique.

![Figure 5.6 — Studio : variante générée avec son score](screens/06-studio-resultats.png){w=14.2}

### 5.3.5 Bibliothèque

Tous les contenus générés sont conservés dans la Bibliothèque (figure 5.7). Un filtre par plateforme et une recherche par mot permettent de les retrouver. Les cartes sont les mêmes que dans le Studio, avec les mêmes actions. Un bouton exporte l'ensemble des contenus affichés en PDF ou en texte.

![Figure 5.7 — Bibliothèque des contenus](screens/07-bibliotheque.png){w=14.2}

### 5.3.6 Mots-clés et visuel

Le panneau « Mots-clés » (figure 5.8) affiche les propositions du modèle, classées par famille. Le bouton « Appliquer au post » remplace les hashtags du texte et crée une nouvelle version.

![Figure 5.8 — Mots-clés et hashtags proposés pour un post](screens/12-mots-cles.png){w=14.2}

Le panneau « Image » (figure 5.9) crée le visuel du post au format du réseau. Le texte de l'image est dessiné par le serveur, à partir du nom de la marque, de l'accroche et de l'appel à l'action. Ce choix évite un défaut connu des générateurs d'images : les mots déformés, surtout en arabe. Le fond est un dégradé aux couleurs de la marque. Un fond généré par IA est possible en renseignant un compte Cloudflare ; cette option n'a pas été essayée avec une vraie clé.

![Figure 5.9 — Visuel créé à partir d'un contenu](screens/13-visuel.png){w=14.2}

### 5.3.7 Calendrier

Le bouton « Planifier » d'un contenu lui attribue une date et une heure. La page Calendrier (figure 5.10) affiche le mois et les publications prévues. Chaque entrée suit quatre statuts : brouillon, validé, planifié, publié. Le calendrier organise le travail ; il ne publie rien de lui-même.

![Figure 5.10 — Calendrier éditorial](screens/15-calendrier.png){w=14.2}

### 5.3.8 Réseaux, compte et pages légales

La page Réseaux (figure 5.11) prépare la liaison avec Instagram et Facebook et affiche un diagnostic de la configuration. Cette liaison est programmée, mais aucune publication réelle n'a abouti : elle est traitée dans les limites.

![Figure 5.11 — Page Réseaux](screens/16-reseaux.png){w=14.2}

La page Mon compte (figure 5.12) rappelle les informations de l'utilisateur et permet de supprimer le compte avec toutes ses données, après confirmation par mot de passe. Les pages légales, accessibles sans connexion, regroupent les mentions légales, la politique de confidentialité et les conditions d'utilisation.

![Figure 5.12 — Page Mon compte](screens/17-mon-compte.png){w=14.2}

## 5.4 Extraits de code commentés

### 5.4.1 La passerelle IA

La méthode `run` de la passerelle résume le traitement de tout appel au modèle : rendre le prompt, appeler, valider, réparer une fois si nécessaire.

```python
async def run(self, task, template, context, output_schema, user_id):
    settings = TASKS[task]                        # température de la tâche
    messages = render_prompt(template, context)   # gabarit Jinja2
    json_schema = output_schema.model_json_schema()

    result, call_id = await self._call(
        task, messages, settings.temperature,
        settings.max_tokens, user_id, json_schema)
    try:
        output = _parse(result.text, output_schema)   # validation Pydantic
        return GatewayResult(output=output, llm_call_id=call_id,
                             repaired=False)
    except _InvalidOutput as first_problem:
        repair_messages = [
            *messages,
            {"role": "assistant", "content": result.text},
            {"role": "user",
             "content": _repair_request(str(first_problem), output_schema)},
        ]
    # un seul appel de réparation, puis une erreur claire
    result, call_id = await self._call(
        f"{task}.repair", repair_messages, REPAIR_TEMPERATURE,
        settings.max_tokens, user_id, json_schema)
```

Le schéma Pydantic sert deux fois : il est transmis au fournisseur pour guider la réponse, puis utilisé pour la vérifier. En cas d'échec, le modèle reçoit sa propre réponse et la description de l'erreur.

### 5.4.2 Une règle du score

La règle de l'appel à l'action illustre la partie mesurable du score. Elle renvoie une fraction et une explication, toutes deux affichées à l'utilisateur.

```python
def _cta(cta: str) -> RuleResult:
    words = _words(cta)
    if not words:
        return 0.0, "Appel à l'action absent."
    if words[0] not in _ACTIONS:
        return 0.25, "Aucun verbe d'action reconnu en début d'appel."
    if len(words) == 1:
        return 0.5, "Verbe d'action sans complément."
    return 1.0, "Verbe d'action suivi d'un complément."
```

C'est cette règle qui a donné 0,25 à « Essaye-le maintenant », puis 1 à « Commandez-le maintenant » dans l'exemple du chapitre 4.

### 5.4.3 Les règles d'une plateforme

Les règles ne sont pas dans le code mais dans un fichier lisible, que l'on peut ajuster sans programmer.

```yaml
instagram:
  label: Instagram
  hook_max_chars: 125
  body_target_chars: 600
  body_max_chars: 2200
  emojis: { min: 2, max: 6 }
  hashtags: { min: 15, max: 20 }
  cta_required: true
```

Ajouter une plateforme revient à ajouter une entrée à ce fichier. C'est ainsi que Pinterest et X ont été ajoutés aux cinq plateformes prévues.
