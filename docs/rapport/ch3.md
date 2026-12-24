# Chapitre 3 — Conception

Ce chapitre présente les choix de conception : l'architecture logique, le modèle de données, les deux parcours principaux sous forme de diagrammes de séquence, l'interface de programmation et la couche d'intelligence artificielle.

## 3.1 Architecture logique

L'application est découpée en trois services, lancés ensemble par Docker Compose (figure 3.1).

![Figure 3.1 — Architecture logique de MarketGen AI](architecture.png){w=16}

L'**interface** est écrite avec Streamlit. Elle affiche les pages, collecte les saisies et appelle l'API. Elle ne contient aucune règle métier et ne connaît aucune clé : si elle était remplacée demain par une autre interface, l'API ne changerait pas.

L'**API** est écrite avec FastAPI. Elle porte toute la logique : validation des entrées, contrôle des droits, appels aux modèles de langage, calcul des scores, accès à la base. Elle n'est pas publiée sur la machine hôte. Seule l'interface peut la joindre, sur le réseau interne de Docker.

La **base de données** est PostgreSQL 16. Elle n'est accessible que par l'API.

Trois services externes sont appelés par l'API seule : les fournisseurs de modèles de langage, Cloudflare Workers AI pour le fond facultatif des visuels, et Meta pour la liaison avec Facebook et Instagram.

L'API est organisée en cinq modules : `auth`, `brands`, `content`, `calendar` et `social`. Chacun suit le même découpage en quatre fichiers. Le fichier `router` déclare les routes, `service` contient la logique, `schemas` décrit les données échangées et `models` décrit les tables. Une règle encadre les dépendances : un module n'importe jamais le routeur d'un autre, seulement son service. La couche d'intelligence artificielle n'est pas un module ; elle est partagée par tous, comme la configuration.

## 3.2 Modèle de données

La base compte vingt tables. La figure 3.2 montre les douze tables centrales et leurs relations.

![Figure 3.2 — Modèle de données simplifié (tables centrales)](modele-donnees.png){h=16.5}

Le modèle suit le parcours de l'utilisateur. Un utilisateur possède des marques. Une marque porte des audiences et des produits. Un brief, rattaché à une marque, produit des contenus, à raison d'un contenu par couple plateforme et variante. Chaque modification d'un contenu crée une nouvelle version ; le contenu garde un pointeur vers sa version courante. Le score et les recommandations sont attachés à une version, et non au contenu, ce qui permet de comparer les notes d'une version à l'autre. Le tableau 3.1 décrit le rôle de chaque table.

Table: Tableau 3.1 — Description des tables

| Table | Rôle |
|---|---|
| `users` | Comptes : adresse e-mail, empreinte du mot de passe, état de vérification |
| `email_codes` | Codes à six chiffres envoyés par e-mail, stockés sous forme d'empreinte |
| `login_attempts` | Échecs de connexion, pour limiter les tentatives |
| `revoked_sessions` | Sessions fermées, dont les jetons sont refusés |
| `brands` | Marques : secteur, ton, langues, objectifs, charte lexicale, Brand Brief |
| `audiences` | Publics d'une marque : tranche d'âge, centres d'intérêt, besoins |
| `products` | Produits : bénéfices, ingrédients, points de vente, prix |
| `briefs` | Demandes de génération : objectif, plateformes, langue, type, ton, sujet |
| `contents` | Un contenu par plateforme et par variante |
| `content_versions` | Versions d'un contenu : accroche, texte, appel à l'action, hashtags, origine |
| `quality_scores` | Note totale et détail des six critères pour une version |
| `recommendations` | Conseils par critère, avec leur priorité et leur état d'application |
| `content_images` | Visuel d'un contenu, avec ses dimensions |
| `calendar_entries` | Date de publication prévue et statut |
| `llm_calls` | Journal des appels au modèle : tâche, fournisseur, jetons, durée, coût estimé |
| `social_accounts` | Liaisons Facebook et Instagram, jetons chiffrés |
| `publications` | Trace des envois vers un réseau social |
| `campaigns`, `performance_metrics`, `visuals` | Tables créées par le schéma initial, non utilisées à ce jour |

Les identifiants sont des UUID. Les listes simples (langues, plateformes, bénéfices) utilisent le type tableau de PostgreSQL, et les structures souples (Brand Brief, hashtags, détail du score) le type JSONB. Le schéma évolue par quatorze migrations Alembic, appliquées automatiquement au démarrage de l'API.

Les trois tables inutilisées correspondent aux fonctions non réalisées : les campagnes (M10), les métriques de performance (M9) et une première conception des visuels, remplacée par `content_images`.

## 3.3 Diagrammes de séquence

### 3.3.1 Génération d'un contenu

La figure 3.3 décrit ce qui se passe quand l'utilisateur clique sur « Générer ».

![Figure 3.3 — Diagramme de séquence de la génération](sequence-generation.png){w=13.8}

L'interface enregistre d'abord le brief, puis demande la génération. L'API vérifie que l'utilisateur n'a pas dépassé son quota quotidien. Elle traite ensuite chaque plateforme du brief ; ces traitements s'exécutent en parallèle. Pour une plateforme, la passerelle prépare le prompt, appelle le modèle, valide la réponse et journalise l'appel. L'API contrôle les faits, fait raccourcir un texte trop long, calcule le score, puis enregistre les contenus.

### 3.3.2 Analyse et optimisation

La figure 3.4 décrit l'évaluation d'une version puis sa réécriture ciblée.

![Figure 3.4 — Diagramme de séquence de l'analyse et de l'optimisation](sequence-analyse-optimisation.png){w=13.8}

L'analyse combine deux sources. L'API calcule d'abord la part du score fondée sur des règles, sans aucun appel externe. Elle demande ensuite au modèle de juger le texte sur les mêmes critères. Les deux résultats sont combinés et enregistrés avec les recommandations. L'optimisation part des conseils que l'utilisateur a cochés : seul ce qui est visé est réécrit, et le résultat devient une nouvelle version, l'ancienne restant consultable.

## 3.4 Conception de l'API REST

L'API expose 54 routes, toutes sous le préfixe `/api/v1` à l'exception du contrôle d'état `/health`. Elle suit les conventions REST : une ressource par chemin, les verbes HTTP pour les actions, des codes de retour explicites. Le tableau 3.2 en donne les routes principales.

Table: Tableau 3.2 — Routes principales de l'API

| Méthode | Chemin | Rôle |
|---|---|---|
| POST | `/auth/register`, `/auth/login`, `/auth/refresh` | Inscription, connexion, renouvellement du jeton |
| POST | `/auth/verify-email`, `/auth/forgot-password`, `/auth/reset-password` | Vérification de l'adresse, mot de passe oublié |
| POST | `/auth/logout`, `/auth/delete-account` | Fermeture de session, suppression du compte |
| GET, POST | `/brands` | Lister et créer les marques |
| GET, PATCH, DELETE | `/brands/{id}` | Lire, modifier, supprimer une marque |
| CRUD | `/brands/{id}/audiences`, `/brands/{id}/products` | Audiences et produits |
| POST | `/brands/{id}/analyze` | M1 : produire le Brand Brief |
| POST | `/brands/{id}/briefs` | Créer un brief |
| POST | `/briefs/{id}/generate` | M2, M3 : trois variantes par plateforme |
| GET | `/brands/{id}/contents` | Bibliothèque, avec filtre et recherche |
| POST | `/contents/{id}/regenerate` | Nouvelle version d'une variante |
| PATCH | `/contents/{id}` | Modification manuelle, qui crée une version |
| POST | `/contents/{id}/keywords` | M4 : mots-clés et hashtags |
| POST | `/versions/{id}/analyze` | M5 : score de qualité |
| GET | `/versions/{id}/recommendations` | M6 : conseils |
| POST | `/versions/{id}/optimize` | M6 : réécriture ciblée |
| POST, GET | `/contents/{id}/image` | M7 : créer et lire le visuel |
| GET, POST | `/brands/{id}/calendar` | M8 : entrées du calendrier |
| GET | `/contents/{id}/export` | M10 : export PDF ou texte |
| GET | `/contents/{id}/versions` | M10 : historique des versions |

Trois principes s'appliquent à toutes les routes. Les entrées et les sorties sont décrites par des schémas Pydantic, si bien qu'une requête mal formée est rejetée avant d'atteindre la logique métier. Toute ressource est rattachée à une marque : si la marque n'appartient pas à l'utilisateur connecté, la réponse est 404, sans indiquer si la ressource existe. Enfin, les routes qui appellent le modèle vérifient d'abord le quota ; au-delà, elles répondent 429.

## 3.5 Conception de la couche IA

Tous les appels aux modèles de langage passent par un point unique, la passerelle IA (*AI Gateway*). Aucun module ne contacte un fournisseur directement. Ce choix répond à trois exigences : changer de modèle sans toucher au reste du code, appliquer partout les mêmes contrôles, et garder une trace de chaque appel.

La figure 3.5 résume le trajet d'un appel, du gabarit de prompt à la réponse validée.

![Figure 3.5 — Trajet d'un appel dans la couche IA](pipeline-ia.png){h=14.5}

### 3.5.1 Fournisseurs et chaîne de secours

Une interface commune décrit ce qu'un fournisseur sait faire : recevoir des messages, une température, une limite de longueur et un schéma de sortie, puis renvoyer un texte et le nombre de jetons consommés. Deux implémentations existent : l'une pour l'API de Google Gemini, l'autre pour tout service compatible avec le format d'OpenAI, ce qui couvre Groq et OpenRouter.

Les fournisseurs sont rangés dans une chaîne, dont l'ordre se règle dans le fichier de configuration. Par défaut, la chaîne essaie Groq, puis un modèle Gemini, puis un second modèle Gemini, puis OpenRouter si une clé est renseignée. Quand un fournisseur répond qu'il est saturé ou indisponible, ou qu'il dépasse le délai, la chaîne passe au suivant. Un fournisseur qui vient d'échouer est mis de côté pendant deux minutes.

### 3.5.2 Gabarits de prompts versionnés

Les prompts ne sont pas écrits dans le code. Chacun est un fichier gabarit Jinja2, dont le nom porte un numéro de version, par exemple `generate_post.v1.j2`. Modifier un prompt revient à créer une nouvelle version du fichier, ce qui permet de comparer deux formulations et de revenir en arrière.

Les textes saisis par l'utilisateur sont placés entre des balises dédiées, et le prompt demande au modèle de ne suivre aucune instruction qui s'y trouverait. Cette précaution limite le risque qu'un nom de produit ou une consigne détournent le comportement du modèle.

### 3.5.3 Sorties JSON validées

Le modèle doit répondre en JSON. La passerelle extrait ce JSON et le valide avec un schéma Pydantic propre à la tâche. Si la réponse est invalide, la passerelle renvoie une seule fois au modèle sa réponse et l'erreur constatée, en lui demandant de corriger. Si la seconde réponse est encore invalide, l'utilisateur reçoit un message d'erreur clair. Le tableau 3.3 liste les six tâches.

Table: Tableau 3.3 — Tâches de la couche IA

| Tâche | Gabarit | Température | Sortie validée |
|---|---|---|---|
| Brand Brief | `brand_brief.v1.j2` | 0,3 | Style, consignes de ton, vocabulaire, trois stratégies |
| Génération | `generate_post.v1.j2` | 0,8 | Trois variantes avec accroche, texte, appel à l'action, hashtags |
| Raccourcissement | `shorten_post.v1.j2` | 0,3 | Texte ramené sous la limite |
| Mots-clés | `keywords_hashtags.v1.j2` | 0,3 | Mots-clés et hashtags classés |
| Analyse | `analyze.v1.j2` | 0,2 | Une note de 0 à 4 et une justification par critère |
| Optimisation | `optimize.v1.j2` | 0,4 | Variante révisée |

La température est élevée pour la création, où l'on veut de la variété, et basse pour l'analyse, où l'on veut de la stabilité.

### 3.5.4 Journal et quotas

Chaque appel est enregistré dans la table `llm_calls` : tâche, fournisseur, modèle, jetons en entrée et en sortie, durée et coût estimé. Ce journal sert à deux contrôles effectués avant chaque appel : une limite quotidienne par utilisateur, fixée à 100 appels, et un plafond global de dépense estimée, fixé à 2 dollars par jour. Il fournit aussi les temps de réponse présentés au chapitre 6.
