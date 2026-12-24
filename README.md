# MarketGen AI

**Plateforme intelligente qui génère, analyse et optimise le contenu marketing d'une marque, du brief au texte prêt à publier.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API%20REST-009688?logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.67-FF4B4B?logo=streamlit&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Tests](https://img.shields.io/badge/tests-280%20r%C3%A9ussis-22C55E)
![Licence](https://img.shields.io/badge/licence-MIT-6366F1)

Projet du module « Développement des Applications Intelligentes », année universitaire 2025–2026.

![Studio : trois variantes avec leur score de qualité](docs/images/screens/06-studio-resultats.png)

Documents : [rapport final](docs/rapport_final.pdf) · [guide technique](docs/guide-technique.md) · [audit du code](AUDIT.md) · [contrôle de cohérence](CHECKLIST.md)

Démonstration du scénario brief → variantes → score → optimisation :

![Démonstration](docs/images/demo.gif)

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Architecture et stack](#architecture-et-stack)
- [Installation](#installation)
- [Utilisation](#utilisation)
- [Structure du dépôt](#structure-du-dépôt)
- [Tests et évaluation](#tests-et-évaluation)
- [Limites](#limites)
- [Perspectives](#perspectives)
- [Équipe](#équipe)
- [Licence](#licence)

## Fonctionnalités

Seules les fonctions qui marchent réellement sont listées ici. L'état exact de chaque module, vérifié dans le code, est dans [AUDIT.md](AUDIT.md).

| Module | Ce que fait l'application |
| --- | --- |
| **M1 — Profil d'entreprise** | Marques, audiences et produits (bénéfices, ingrédients, points de vente, prix). L'IA rédige un Brand Brief : style, consignes de ton, vocabulaire, trois stratégies de contenu. |
| **M2 — Génération** | Un brief donne trois variantes par plateforme : émotionnelle, informative, promotionnelle. Chaque variante a une accroche, un texte, un appel à l'action et des hashtags. |
| **M3 — Adaptation aux plateformes** | Sept plateformes : Instagram, Facebook, LinkedIn, TikTok, Pinterest, X et e-mail. Les règles de longueur et de hashtags de chacune guident le prompt et le contrôle après génération. Quatre langues : français, arabe, darija, anglais. |
| **M4 — Mots-clés et hashtags** | Mots-clés du post et hashtags classés (marque, niche, général), proposés par le modèle de langage et plafonnés par réseau. |
| **M5 — Content Quality Score** | Note sur 100 selon six critères. 40 % viennent de règles vérifiables, 60 % du jugement d'un modèle de langage, avec une justification par critère. |
| **M6 — Recommandations et optimisation** | Un conseil par critère faible. « Optimiser avec l'IA » réécrit les seuls points choisis et crée une nouvelle version. |
| **M7 — Visuel du post** | Image au format du réseau, texte dessiné par le serveur en latin comme en arabe. |
| **M8 — Calendrier** | Date de publication, statuts brouillon → validé → planifié → publié, vue du mois. |
| **M10 — Historique et export** | Versions de chaque contenu avec leur score, recherche, filtre par réseau, export PDF et TXT. |
| **Comptes et sécurité** | Inscription avec vérification de l'e-mail, sessions JWT révocables, limite de tentatives, mot de passe oublié, suppression du compte, plafond quotidien d'appels à l'IA. |

Deux garde-fous s'appliquent à chaque texte généré :

- **Sortie validée.** La réponse du modèle doit être un JSON conforme à un schéma Pydantic. Sinon, une seule réparation est tentée, puis une erreur claire est renvoyée.
- **Faits contrôlés.** Un ingrédient, un prix ou une promesse absents de la fiche produit sont signalés sous « À vérifier avant publication ». Le texte n'est pas bloqué : la décision reste à l'utilisateur.

## Architecture et stack

![Architecture](docs/images/architecture.png)

L'interface ne contient aucune règle métier : elle appelle l'API, seule à accéder à la base, aux modèles de langage et aux clés.

| Couche | Technologies |
| --- | --- |
| Interface | Streamlit 1.67, 9 pages |
| API | FastAPI, Pydantic 2, 54 routes sous `/api/v1` |
| Données | PostgreSQL 16, SQLAlchemy 2 asynchrone, 14 migrations Alembic, 20 tables |
| IA | Passerelle unique, gabarits de prompts Jinja2 versionnés, chaîne de secours Groq → Gemini → OpenRouter |
| Médias | Pillow (visuels), fpdf2 (PDF) |
| Qualité | pytest, ruff, Docker Compose |

Les autres diagrammes sont dans [docs/images/](docs/images/) : [cas d'utilisation](docs/images/cas-utilisation.png), [modèle de données](docs/images/modele-donnees.png), [pipeline IA](docs/images/pipeline-ia.png), [séquence de génération](docs/images/sequence-generation.png), [séquence d'analyse et d'optimisation](docs/images/sequence-analyse-optimisation.png). Leurs sources PlantUML sont dans [docs/images/sources/](docs/images/sources/).

## Installation

**Prérequis :** Docker et Docker Compose. Une clé d'API pour au moins un fournisseur de modèles : [Groq](https://console.groq.com/keys) ou [Google AI Studio](https://aistudio.google.com/apikey), tous deux avec une offre gratuite.

**1. Cloner le dépôt et préparer la configuration**

```bash
git clone https://github.com/ghafour-benefys/marketgen-ai.git
cd marketgen-ai
cp .env.example .env
```

Dans `.env`, remplacez les valeurs `change-me` (mot de passe PostgreSQL, `JWT_SECRET`) et renseignez `GROQ_API_KEY` ou `GEMINI_API_KEY`. Le fichier `.env` n'est jamais commité.

**2. Démarrer l'application**

```bash
docker compose up -d --build
```

Les migrations sont appliquées au démarrage de l'API. Pour les rejouer à la main après une mise à jour :

```bash
docker compose exec api alembic upgrade head
```

**3. Créer le compte et la marque de démonstration**

```bash
docker compose exec api python -m scripts.seed_demo
```

Le script crée un compte déjà vérifié et la marque de cosmétiques « Éclat Atlas », avec deux audiences et trois produits. Il ne fait aucun appel à l'IA.

| | |
| --- | --- |
| Adresse | http://localhost:8501 |
| Compte de démonstration | `demo@marketgen.example` |
| Mot de passe | `Demo-MarketGen-2026` |

Ce compte sert à la démonstration locale ; supprimez-le avant toute mise en ligne. Pour créer votre propre compte, sans serveur SMTP, le code de vérification est écrit dans les journaux : `docker compose logs api | grep -A4 "E-mail non envoyé"`.

Toutes les variables d'environnement, la mise en production et la sauvegarde sont décrites dans le [guide technique](docs/guide-technique.md).

## Utilisation

Le scénario suivant a été joué le 24 décembre 2026 avec le compte de démonstration. Les textes et les notes des captures sont de vraies réponses du modèle.

**1. La marque.** Dans **Marques**, « Éclat Atlas » est décrite une fois : secteur, ton, langues, mots à utiliser et à éviter, audiences, produits. Le bouton **Analyser mon profil** produit le Brand Brief.

![Brand Brief](docs/images/screens/04-brand-brief.png)

**2. Le brief.** Dans le **Studio**, on choisit le produit, le sujet (« Lancement du Sérum Éclat à l'huile d'argan »), les réseaux (Instagram et Facebook), le ton et la langue.

![Brief dans le Studio](docs/images/screens/05-studio-brief.png)

**3. Les variantes.** **Générer** produit trois variantes par réseau, chacune avec sa note. Les six variantes de ce scénario ont obtenu entre 78,75 et 94 sur 100.

**4. Le score.** Le panneau **Qualité** détaille les six critères. Ici, la variante informative pour Instagram obtient 78,75 : son appel à l'action, « Essaye-le maintenant », ne reçoit que 8,25 points sur 15.

![Détail du score](docs/images/screens/08-score-qualite.png)

**5. L'optimisation.** Le panneau **Recommandations** propose de retravailler l'appel à l'action. **Optimiser avec l'IA** crée la version 2, dont l'appel devient « Commandez-le maintenant ». La note passe de 78,75 à 89,25. La version 1 reste dans l'historique.

![Historique après optimisation](docs/images/screens/11-historique.png)

Chaque contenu peut ensuite recevoir des mots-clés, un visuel et une date dans le calendrier, puis être exporté en PDF ou en texte. Toutes les captures sont dans [docs/images/screens/](docs/images/screens/).

## Structure du dépôt

```
marketgen-ai/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/          configuration, base de données, sécurité, e-mails
│   │   ├── ai/            passerelle, fournisseurs, quotas, contrôle des faits,
│   │   │                  règles des plateformes, gabarits de prompts
│   │   └── modules/
│   │       ├── auth/      comptes et sessions
│   │       ├── brands/    marques, audiences, produits, Brand Brief (M1)
│   │       ├── content/   briefs, génération, score, recommandations,
│   │       │              optimisation, visuels, export (M2 à M7, M10)
│   │       ├── calendar/  calendrier éditorial (M8)
│   │       └── social/    liaison Facebook et Instagram
│   ├── alembic/           14 migrations
│   ├── scripts/           seed_demo.py, eval_briefs.py, send_test_email.py
│   └── tests/             280 tests
├── streamlit_app/
│   ├── Home.py
│   ├── pages/             Connexion, Marques, Studio, Bibliothèque, Calendrier,
│   │                      Réseaux, Mon compte, Informations légales
│   ├── ui/                thème, composants, carte de contenu
│   └── api_client.py
├── docs/
│   ├── rapport_final.pdf  rapport final (version Word à côté)
│   ├── rapport/           sources Markdown du rapport et script d'assemblage
│   ├── images/            diagrammes, captures, sources PlantUML
│   ├── guide-technique.md
│   └── archives/          documents intermédiaires datés
├── ops/backup/            sauvegarde de PostgreSQL
├── docker-compose.yml
├── AUDIT.md               état réel de chaque module
├── CHECKLIST.md           cohérence entre dépôt, rapport et présentation
└── .env.example
```

Chaque module de l'API suit le même découpage : `router`, `service`, `schemas`, `models`. Un module n'importe jamais le routeur d'un autre, seulement son service.

## Tests et évaluation

```bash
docker compose exec api pytest          # 280 tests
docker compose exec api alembic check   # modèles et migrations alignés
ruff check .                            # depuis la racine
```

Les tests s'exécutent contre une base PostgreSQL dédiée, créée automatiquement. Aucun test n'appelle un vrai modèle : un double de test le remplace.

La génération a aussi été évaluée avec de vrais appels, par `scripts/eval_briefs.py`, qui rejoue 20 briefs variés (4 objectifs, 5 plateformes, 4 langues). Résultats du 24 décembre 2026 :

| Mesure | Passe 1 (2 briefs en parallèle) | Passe 2 (1 brief à la fois) |
| --- | --- | --- |
| Briefs aboutis | 17 sur 20 | 20 sur 20 |
| JSON valides au premier essai, parmi les réponses reçues | 17 sur 17 | 20 sur 20 |
| Dépassements de longueur | 0 | 0 |
| Durée médiane d'un brief | 4,0 s | 5,6 s |
| Brief le plus lent | 45,3 s | 12,8 s |

Les trois échecs de la première passe viennent des fournisseurs gratuits, saturés au même moment (limite de débit chez Groq, surcharge chez Gemini). Aucune réponse reçue n'était invalide.

## Limites

- **Tableau de bord (M9) non réalisé.** Pas d'import de statistiques ni de suivi de l'engagement.
- **Publication directe non aboutie.** La liaison Facebook et Instagram est programmée et testée par simulation, mais aucune publication réelle n'a été faite : l'application Meta n'a pas obtenu ses autorisations.
- **Pas de publication automatique.** Le calendrier planifie, il ne publie pas à l'heure prévue.
- **Historique incomplet (M10).** Pas de comparaison côte à côte de deux versions, pas de campagnes.
- **Pas de traitement local du langage.** Les mots-clés viennent du modèle de langage, pas d'une bibliothèque comme spaCy.
- **Le score ne prédit pas la performance.** Il estime la qualité éditoriale selon une grille, sans lien mesuré avec l'engagement réel.
- **Dépendance aux offres gratuites.** Les quotas des fournisseurs limitent le débit, comme le montre la première passe d'évaluation.
- **Darija non évaluée par des locuteurs.** Les textes sont produits, leur qualité n'a pas été mesurée.
- **Application non hébergée.** Elle fonctionne en local avec Docker.

## Perspectives

- Tableau de bord des performances, puis modèle supervisé reliant le score aux résultats réels.
- Publication automatique à l'heure planifiée, une fois l'application Meta validée.
- Évaluation de la darija par des locuteurs, et extraction de mots-clés par NLP local.
- Comparaison de versions et campagnes.
- Interface React, l'API étant déjà indépendante de Streamlit.
- Mise en ligne en HTTPS et intégration continue.

## Équipe

| Membre | Contribution principale |
| --- | --- |
| Abdelghafour Mikali | Architecture, API FastAPI, couche IA, intégration |
| Mohamed Aouijil | Score de qualité, recommandations, optimisation, relais de publication |
| Diaa Abou Amer Eddine | Interface Streamlit, calendrier, export |
| Ayman Elgarnaoui | Tests, évaluation, visuels, documentation |

## Licence

Ce projet est distribué sous licence [MIT](LICENSE).
