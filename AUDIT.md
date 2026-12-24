# Audit du dépôt MarketGen AI

Audit réalisé le 24 décembre 2026 sur le commit `d8ecd08` (branche `main`), puis mis à jour
le même jour après le nettoyage, l'évaluation et le scénario de démonstration. Chaque constat
vient de la lecture du code ou d'une commande lancée ce jour-là. Les livrables finaux (README,
rapport) ne décrivent comme « réalisé » que ce qui est marqué **Fait** ou **Fait autrement**
ci-dessous. Les suites données aux écarts sont en section 5.

## 1. Chiffres mesurés

| Mesure | Valeur | Commande |
|---|---|---|
| Tests automatisés | 280 réussis sur 280 (26 fichiers) ; 278 avant l'ajout des deux tests de `eval_briefs` | `docker compose exec api pytest -q` |
| Lint | aucune erreur | `ruff check .` |
| Formatage | 23 fichiers sur 107 s'écartent du format ruff. Le formateur n'est pas appliqué : il déplace des annotations et crée 41 erreurs de lint. La convention du projet est `ruff check`. | `ruff format --check .` |
| Routes de l'API | 54 (53 sous `/api/v1` + `/health`) | schéma OpenAPI de l'application |
| Pages Streamlit | 9 (accueil + 8 pages) | `streamlit_app/` |
| Migrations Alembic | 14, base à jour | `alembic check` |
| Tables PostgreSQL | 20 | `pg_stat_user_tables` |
| Gabarits de prompts | 6 versionnés (+ 2 fragments partagés) | `backend/app/ai/prompts/` |
| Plateformes | 7 | `backend/app/ai/platform_rules.yaml` |
| Langues | 4 : français, arabe, darija, anglais | `backend/app/core/enums.py` |
| Commits | 45 au début de l'audit (43 « ghafo », 2 « Mohamed ») | `git shortlog -sne` |
| Couverture de tests | non mesurée (pytest-cov absent) | — |
| Évaluation, passe 1 (2 briefs en parallèle) | 17 briefs aboutis sur 20, 51 variantes sur 60, 17 JSON valides au premier essai sur 17 réponses reçues, 0 dépassement de longueur, médiane 4,0 s, maximum 45,3 s | `python -m scripts.eval_briefs --concurrency 2` |
| Évaluation, passe 2 (1 brief à la fois) | 20 sur 20, 60 variantes sur 60, 20 JSON valides au premier essai sur 20, 0 dépassement, médiane 5,6 s, maximum 12,8 s | `python -m scripts.eval_briefs --concurrency 1` |
| Scénario de démonstration | 9 variantes notées de 78,75 à 94 ; une optimisation, de 78,75 à 89,25 | navigateur, compte de démonstration |

## 2. État par module

| Module | État | Ce qui existe réellement | Ce qui manque |
|---|---|---|---|
| **M1** Profil d'entreprise | **Fait** | Marques, audiences, produits (avec ingrédients et points de vente), Brand Brief rédigé par l'IA. 17 routes `brands`, page Marques, 29 tests (marques, Brand Brief, faits produit). | — |
| **M2** Génération | **Fait** | Brief → 3 variantes (émotionnelle, informative, promotionnelle) par plateforme, régénération, édition manuelle. Sorties JSON validées par Pydantic, réparation automatique. Chaîne de fournisseurs Groq → Gemini → Gemini de secours → OpenRouter. 79 tests (génération, passerelle IA, fournisseurs). | — |
| **M3** Adaptation plateformes | **Fait, étendu** | 7 plateformes (Instagram, Facebook, LinkedIn, TikTok, Pinterest, X, e-mail) avec règles de longueur et de hashtags, raccourcissement automatique. | — |
| **M4** Mots-clés et hashtags | **Fait autrement** | Bouton « Mots-clés » par post : mots-clés et hashtags classés, proposés par le modèle de langage, plafonnés par réseau et contrôlés contre la fiche produit. 5 tests. | Aucun NLP local (ni spaCy ni KeyBERT) : le rapport ne doit pas en parler comme d'une réalisation. |
| **M5** Content Quality Score | **Fait** | Grille de 6 critères sur 100 (clarté 20, cible 20, marque 15, appel à l'action 15, lisibilité 15, plateforme 15). Score par règles seules, ou hybride : 0,4 × règles + 0,6 × note du modèle. Route `POST /versions/{id}/analyze`. 26 tests. Vérifié dans le navigateur : le Studio affiche le score hybride dès la génération. | Le jugement du modèle varie d'un appel à l'autre ; le score n'a pas été comparé à des évaluateurs humains. |
| **M6** Recommandations et optimisation | **Fait** | Recommandations tirées du score, réécriture ciblée « optimiser » qui crée une nouvelle version. Routes `GET /versions/{id}/recommendations` et `POST /versions/{id}/optimize`. 18 tests. Parcours complet exercé dans le navigateur (78,75 → 89,25 sur une variante). | Une seule optimisation mesurée : pas de conclusion générale sur son efficacité. |
| **M7** Visuels | **Fait autrement** | Image de post : texte dessiné sur un fond (latin et arabe), fond optionnel généré par Cloudflare Workers AI. Synchrone. 18 tests. | Pas de tâche asynchrone ni de prompt d'image éditable. Le fond Cloudflare n'a jamais été essayé avec une vraie clé. La table `visuals` est vide et inutilisée. |
| **M8** Calendrier | **Partiel** | Page Calendrier : date et heure, statuts brouillon → validé → planifié → publié, vue du mois. 5 tests. | Pas de publication automatique à l'heure prévue, pas de planning automatique. |
| **M9** Tableau de bord | **Non fait** | Seuls des compteurs sur la page d'accueil (`/brands/stats`). Table `performance_metrics` créée et vide. | Import CSV, CTR, engagement, graphiques. |
| **M10** Historique | **Partiel** | Versions d'un contenu, recherche, filtre par réseau, export PDF et TXT d'un contenu ou de toute la bibliothèque. 4 tests d'export. | Comparaison côte à côte de deux versions, campagnes (table `campaigns` vide). |

### Hors cahier des charges initial

| Élément | État | Remarque |
|---|---|---|
| Comptes et sécurité | **Fait** | Inscription, vérification d'e-mail, limitation des tentatives, rafraîchissement et révocation de session, réinitialisation et suppression de compte. 10 routes, 43 tests. |
| Quotas d'appels IA et journal des appels | **Fait** | Table `llm_calls`, budget quotidien par utilisateur. |
| Publication directe Facebook / Instagram | **Partiel** | Code complet et 47 tests simulés, mais **aucune publication réelle n'a jamais abouti** : l'application Meta n'a pas ses permissions. Va dans « Limites et perspectives ». |
| Sauvegarde et fichier de production | **Fait, non déployé** | `ops/backup/`, `docker-compose.prod.yml`. Rien n'est hébergé. |

## 3. Pages Streamlit

| Page | Rôle | État |
|---|---|---|
| Accueil (`Home.py`) | Compteurs et raccourcis | Fait |
| Connexion | Connexion, inscription, vérification, mot de passe oublié | Fait |
| Marques | Marque, audiences, produits, Brand Brief | Fait |
| Studio | Brief, génération, score, optimisation | Fait |
| Bibliothèque | Recherche, filtre, versions, export | Fait |
| Calendrier | Planification manuelle | Fait |
| Réseaux | Liaison Facebook / Instagram, diagnostic | Affichage vérifié le 21 décembre ; liaison réelle non aboutie |
| Mon compte | Mot de passe, suppression | Fait |
| Informations légales | Mentions, confidentialité | Fait |

## 4. Écarts constatés au début de l'audit

| Sujet | Constat initial |
|---|---|
| Visibilité du dépôt | Privé. Collaborateurs : `ghafour-benefys`, `mohamedaoui`, `Aymanelgr`, `diaaeddineza`. |
| Secrets dans l'historique | Aucun trouvé (clés Google, Groq, OpenRouter, Meta, clés privées, affectations de secrets). `.env` n'a jamais été commité. |
| `.gitignore` | Manquaient `venv/`, `*.db`, `.streamlit/secrets.toml`, `node_modules/`, `.DS_Store`. |
| Licence | Aucun fichier `LICENSE`. |
| Code mort, `print`, TODO | Aucun `print` de débogage ni TODO. Tables inutilisées : `visuals`, `campaigns`, `performance_metrics`. |
| `seed_demo.py` | Absent. |
| `eval_briefs.py` | Présent, mais en panne : son jeu de données n'avait pas les champs `ingredients` et `sales_points` attendus par le gabarit. |
| Documents existants | `rapport-avancement`, `questions-techniques`, `rapport-technique-code` et `presentation-technique.pptx` annonçaient M5 et M6 « non réalisés » et 206 ou 207 tests. |
| Démarrage depuis un clone neuf | Non vérifié. |
| Outils de mise en page | Pandoc, LaTeX, LibreOffice et Node absents du poste. Word, PowerPoint et Java présents. |
| Identité du groupe | Établissement, membres et encadrant non renseignés. |

## 5. Suites données

| Sujet | Ce qui a été fait | Reste ouvert |
|---|---|---|
| `.gitignore`, licence | `.gitignore` complété, licence MIT ajoutée au nom des quatre membres. | — |
| `seed_demo.py` | Écrit : compte vérifié et marque « Éclat Atlas » (2 audiences, 3 produits), relançable sans doublon. | Le compte de démonstration est à supprimer avant une mise en ligne. |
| `eval_briefs.py` | Réparé et couvert par 2 tests. Lancé deux fois (section 1). | Les journaux bruts ne sont pas dans le dépôt : ils contiennent un identifiant d'organisation. |
| Documents intermédiaires | Déplacés dans `docs/archives/`, présentation du 17 décembre comprise. | Ils décrivent l'état du projet à leur date, pas l'état final. |
| Clone neuf | Vérifié dans un dossier temporaire : construction, 3 services sains, migration `0014`, `seed_demo`, connexion dans le navigateur. | — |
| Diagrammes et captures | 6 diagrammes PlantUML (sources dans `docs/images/sources/`) et 18 captures 1440 × 900 de l'application réelle. | — |
| README | Réécrit ; le détail technique est dans `docs/guide-technique.md`. | — |
| Rapport final | `docs/rapport_final.pdf` (63 pages, dont 42 de l'introduction à la conclusion), sources dans `docs/rapport/`. | Établissement et encadrant à renseigner sur la page de garde. |
| Présentation | Préparée par l'équipe, hors de cet audit. | À déposer dans `docs/presentation.pptx` ; voir `CHECKLIST.md` pour les chiffres à aligner. |
| Identité du groupe | Quatre membres : Abdelghafour Mikali, Mohamed Aouijil, Diaa Abou Amer Eddine, Ayman Elgarnaoui. | Établissement, encadrant, orthographe d'un nom (voir `CHECKLIST.md`). |
| Visibilité du dépôt | Rendu public pour la remise, avec l'étiquette `v1.0.0`. | Les clés collées dans une conversation le 17 décembre restent à régénérer. |

## 6. Ce qui n'a pas été vérifié

- Publication réelle sur Facebook ou Instagram, et relais avec un vrai tunnel.
- Fond d'image généré par Cloudflare avec une vraie clé.
- Couverture de code (pytest-cov absent).
- Qualité rédactionnelle des textes en darija et en arabe par des locuteurs.
- Comportement avec plusieurs utilisateurs simultanés ; aucun déploiement.
