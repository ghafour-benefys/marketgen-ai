# MarketGen AI

Plateforme SaaS qui génère, analyse et optimise du contenu marketing avec l'IA.

- **Phase 1 — socle** : API, schéma de données complet, authentification, marques,
  interface au niveau d'un produit SaaS.
- **Phase 2 — IA** : analyse du profil de marque (Brand Brief), génération de contenu
  par plateforme en trois variantes, versions, bibliothèque.

| Connexion | Accueil |
| --- | --- |
| ![Écran de connexion en deux panneaux](docs/screenshots/connexion.png) | ![Accueil avec indicateurs](docs/screenshots/accueil.png) |

| Marques, produits et audiences | Brand Brief |
| --- | --- |
| ![Page Marques](docs/screenshots/marques.png) | ![Analyse du profil de marque](docs/screenshots/brand-brief.png) |

| Studio — 3 variantes par plateforme | Bibliothèque et historique des versions |
| --- | --- |
| ![Studio](docs/screenshots/studio.png) | ![Bibliothèque](docs/screenshots/bibliotheque.png) |

| Studio — darija, de droite à gauche | Assistant de création | Mobile |
| --- | --- | --- |
| ![Studio en darija](docs/screenshots/studio-darija.png) | ![Étape 3 de l'assistant](docs/screenshots/assistant-ton.png) | ![Connexion sur mobile](docs/screenshots/mobile-connexion.png) |

> Ces captures datent d'avant le passage à Gemini : les textes du Studio et du Brand Brief
> y sont des exemples de démonstration, et le menu affiche encore deux entrées retirées
> depuis. Elles restent à refaire avec de vraies réponses Gemini.

## Démarrage

Prérequis : Docker et Docker Compose.

```bash
cp .env.example .env          # puis remplacez les valeurs « change-me »
docker compose up --build
```

Dans un second terminal, appliquez les migrations :

```bash
docker compose exec api alembic upgrade head
```

> Le service `api` exécute déjà `alembic upgrade head` à son démarrage : la commande
> ci-dessus sert surtout après l'ajout d'une migration, sans redémarrer.

| Service | Adresse |
| --- | --- |
| Interface Streamlit | http://localhost:8501 |
| API | non publiée : jointe uniquement par l'interface, sur le réseau Docker (`http://api:8000`). Documentation `/docs` fermée sauf `ENABLE_DOCS=true` |
| PostgreSQL 16 | interne au réseau Docker (`db:5432`) |

Parcours type : créer un compte, créer une marque avec l'assistant, cliquer sur
**Analyser mon profil** (page Marques), puis saisir un brief dans le **Studio** ; les
contenus générés se retrouvent dans la **Bibliothèque**.

### Variables d'environnement

| Variable | Rôle |
| --- | --- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Compte et base créés par le service `db` |
| `DATABASE_URL` | Connexion du backend (`postgresql+asyncpg://…`), cohérente avec les trois valeurs ci-dessus |
| `JWT_SECRET` | Clé de signature des jetons. Générez-la : `python -c "import secrets; print(secrets.token_hex(32))"` |
| `GEMINI_API_KEY` | Clé de l'API Google Gemini, obligatoire. À créer sur [Google AI Studio](https://aistudio.google.com/apikey). Lue uniquement par le service `api` |
| `GEMINI_MODEL` | Modèle utilisé, `gemini-4-hydrogen` par défaut (modèle généraliste recommandé par Google) |
| `AI_DAILY_CALL_LIMIT` | Appels au modèle autorisés par utilisateur sur 24 h glissantes (`100` ; `0` = illimité) |
| `GEMINI_THINKING_LEVEL`, `LLM_TIMEOUT_SECONDS` | Facultatifs : profondeur de réflexion (`low`) et délai d'une génération (`60`) |
| `API_URL` | Adresse du backend vue par Streamlit (`http://api:8000` dans Docker) |

Aucun secret n'est écrit dans le code ; `.env` est ignoré par Git. Après avoir modifié
`.env`, relancez `docker compose up -d` pour que le service `api` relise la configuration.

## Couche IA

Tout passe par `backend/app/ai/` :

- `providers.py` — interface `LLMProvider.complete(messages, temperature, max_tokens)`
  qui renvoie `LLMResult(text, prompt_tokens, completion_tokens, model)`.
  `GeminiProvider` appelle l'API Gemini avec le SDK officiel `google-genai` et demande
  une sortie JSON conforme au schéma attendu. C'est le seul fournisseur de l'application.
- `quota.py` — limite d'usage par utilisateur (`AI_DAILY_CALL_LIMIT`), calculée sur le
  journal `llm_calls` ; au-delà, les routes IA répondent 429 avec un message clair.
- `gateway.py` — `AIGateway.run(task, template, context, output_schema, user_id)` :
  1. rend le prompt depuis un gabarit Jinja2 ;
  2. appelle le fournisseur avec la température de la tâche (0,8 création, 0,3 analyse) ;
  3. extrait le JSON et le valide avec le schéma Pydantic ;
  4. si la sortie est invalide, fait **un seul** appel de réparation, puis lève une
     erreur claire (HTTP 502) ;
  5. journalise chaque appel dans `llm_calls` (jetons, latence, coût estimé).
- `prompts/` — gabarits versionnés : `brand_brief.v1.j2`, `generate_post.v1.j2`,
  `shorten_post.v1.j2`. Tout texte saisi par l'utilisateur est placé entre
  `<donnees_utilisateur>` et le prompt interdit de suivre les instructions qui s'y
  trouvent ; les chevrons de la saisie sont neutralisés pour qu'elle ne puisse pas
  refermer la balise.
- `platform_rules.yaml` — par plateforme : longueurs cible et maximale, emojis,
  hashtags, structure et ton. Ces règles alimentent le prompt **et** le contrôle des
  longueurs après génération.

Génération (`POST /briefs/{id}/generate`) : un appel au modèle par plateforme, exécutés
en parallèle (`asyncio.gather`), le tout borné à 60 s. Chaque appel renvoie 3 variantes
(`emotional`, `informative`, `promotional`). Si un texte dépasse sa limite, une version
raccourcie est demandée **une fois** ; un dépassement qui subsiste est conservé et
signalé (`warnings`) plutôt que tronqué.

À savoir :

- **Température.** Les modèles Gemini 4 ignorent le paramètre `temperature` et l'API
  annonce qu'elle le refusera : `GeminiProvider` ne le transmet pas. La profondeur se
  règle par `GEMINI_THINKING_LEVEL`.
- **Erreurs.** Clé absente ou refusée (503), quota Gemini ou limite d'usage dépassés
  (429), Gemini indisponible (503), délai dépassé (504), réponse vide ou bloquée (502) :
  chaque cas renvoie un message en français affiché tel quel dans l'interface. Une
  erreur réseau, un 429 ou un 5xx déclenchent un seul nouvel essai automatique.
- **Coût.** `llm_calls.cost` est estimé avec les prix publics de l'offre payante
  (`PRICES_PER_MTOK` dans `providers.py`) ; sur l'offre gratuite, rien n'est facturé.
- **Délai de 60 s.** Une génération comprend un appel par plateforme, plus
  éventuellement une réparation et un raccourcissement. Avec un modèle lent ou beaucoup
  de plateformes, le délai peut être atteint (HTTP 504, rien n'est enregistré) :
  réduisez le nombre de plateformes, choisissez un modèle plus rapide via `GEMINI_MODEL`,
  ou augmentez `LLM_TIMEOUT_SECONDS`.
- **Migrations.** 0003 ajoute `briefs.tone` (ton choisi pour une génération). 0002 :
  `content_versions` gagne `hook` et `extras` (objet et aperçu de
  l'e-mail, scènes TikTok), absents du schéma initial.

### Évaluer la génération

```bash
docker compose exec api python -m scripts.eval_briefs   # appelle Gemini (jetons consommés)
```

Le script rejoue 20 briefs (marque de cosmétiques ; objectifs, plateformes, langues et
types de contenu variés) par le même code que l'API, sans rien écrire en base. Il
affiche le taux de JSON valides, les dépassements de longueur avant et après
raccourcissement, la durée du brief le plus lent et le coût estimé. Il fait au moins
21 appels au modèle.

## Tests et lint

```bash
docker compose exec api pytest          # 56 tests
docker compose exec api alembic check   # les modèles et les migrations sont alignés
ruff check . && ruff format --check .   # depuis la racine (pip install ruff)
```

Les tests s'exécutent contre PostgreSQL (types `ARRAY`, `JSONB`, `ENUM`), dans une base
dédiée `<POSTGRES_DB>_test` créée automatiquement ; vos données ne sont pas touchées.
**Aucun test n'appelle Gemini** : ils injectent un double de test (`tests/fakes.py`),
qui ne fait pas partie de l'application.

Ils couvrent l'authentification et les marques (phase 1), puis : validation des schémas,
réparation d'un JSON invalide (une seule tentative), respect des longueurs et
raccourcissement, journal `llm_calls`, délai dépassé, versions (régénération, édition
manuelle), filtres de la bibliothèque, isolation entre marques et entre utilisateurs.

## Architecture

```
marketgen-ai/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/            config, database, security, enums, db_types, planned_models
│   │   ├── ai/              providers, gateway, rules, errors, platform_rules.yaml, prompts/
│   │   └── modules/
│   │       ├── auth/        router, service, schemas, models
│   │       ├── brands/      marques, audiences, produits, analyse du profil (M1)
│   │       └── content/     briefs, génération (M2/M3), versions, bibliothèque
│   ├── alembic/             0001 : les 14 tables · 0002 : hook et extras des versions
│   ├── scripts/             eval_briefs.py
│   └── tests/
├── streamlit_app/
│   ├── Home.py
│   ├── pages/               1_Connexion, 2_Marques, 3_Studio, 4_Bibliotheque
│   ├── ui/                  theme, styles.css, components, content_view, shell, constants
│   ├── assets/logo.svg
│   └── api_client.py
├── docker-compose.yml
└── .env.example
```

**Règle des modules.** Chaque module backend a `router` / `service` / `schemas` / `models`.
Un module n'importe jamais le router d'un autre, seulement son service : `content`
s'appuie sur `brands.service` (marque courante, produit, audience, Brand Brief), et le
router de `brands` demande à `content.service` ses compteurs pour l'accueil. La couche
`ai/` n'est pas un module : elle est commune, comme `core/`.

**Tables des phases suivantes.** Les modèles des tables pas encore utilisées (campagnes,
scores, recommandations, visuels, calendrier, métriques) restent dans
`app/core/planned_models.py`, avec le journal `llm_calls`.

### API (`/api/v1`)

| Méthode | Chemin | |
| --- | --- | --- |
| POST | `/auth/register`, `/auth/login`, `/auth/refresh` | Jetons d'accès (15 min) et de rafraîchissement (7 jours) |
| GET | `/auth/me` | Utilisateur courant |
| GET, POST | `/brands` | Liste, création (avec audiences initiales facultatives) |
| GET | `/brands/stats` | Compteurs de l'accueil |
| GET, PATCH, DELETE | `/brands/{brand_id}` | |
| CRUD | `/brands/{brand_id}/audiences`, `/brands/{brand_id}/products` | |
| POST | `/brands/{brand_id}/analyze` | M1 — produit et enregistre le Brand Brief |
| POST | `/brands/{brand_id}/briefs` | Crée un brief |
| POST | `/briefs/{brief_id}/generate` | 3 variantes par plateforme du brief |
| GET | `/brands/{brand_id}/contents?platform=&q=` | Bibliothèque (version courante) |
| GET | `/contents/{id}/versions` | Historique |
| POST | `/contents/{id}/regenerate` | Nouvelle version générée de la même variante |
| PATCH | `/contents/{id}` | Édition manuelle → nouvelle version (`source="manual"`) |

Toute ressource est rattachée à une marque : **404** si elle n'appartient pas à
l'utilisateur, sans appel au modèle.

## Design

Le système de design tient dans `streamlit_app/ui/` :

- `theme.py` — `apply_theme()`, premier appel de chaque page : configuration, polices
  (Plus Jakarta Sans, Inter, Noto Kufi Arabic) et injection de la feuille de style ;
- `styles.css` — jetons (couleurs, rayons, ombres), habillage des widgets Streamlit et
  classes `.mg-*` des composants ;
- `components.py` — `page_header`, `hero`, `kpi_card`, `card`, `badge`, `empty_state`,
  `stepper`, `action_card`, `choice_card`, `palette_preview`, toasts ;
- `content_view.py` — carte d'une variante générée et ses actions (copier, régénérer,
  modifier, historique), partagée par le Studio et la Bibliothèque ;
- `shell.py` — garde d'authentification, barre latérale (marque active, navigation,
  carte utilisateur), messages flash.

À savoir :

- **Version de Streamlit figée** (`streamlit==1.67.*`). La feuille de style cible les
  `data-testid` de cette série ; après une montée de version, parcourez les pages pour
  vérifier le rendu.
- **Polices et icônes** viennent de Google Fonts et de jsDelivr (Bootstrap Icons) : le
  navigateur doit avoir accès à Internet.
- **Droite à gauche** : les contenus générés en arabe ou en darija s'affichent de droite
  à gauche (`<div dir="rtl">`). L'interface elle-même reste en français ;
  `st.session_state["ui_lang"] = "ar"` la bascule en RTL.
- **Session** : les jetons vivent dans `st.session_state`. Recharger l'onglet du navigateur
  (F5) déconnecte donc l'utilisateur ; la persistance par cookie est à prévoir.
- Le calendrier éditorial et les performances ne sont pas développés : ils n'apparaissent
  ni dans la navigation ni sur l'accueil.
