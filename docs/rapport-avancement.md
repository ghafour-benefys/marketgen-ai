# MarketGen AI — Rapport d'avancement

**Date : 16 décembre 2026.** Référence : « MarketGen AI — Conception technique » (25 novembre 2026).
État du code : branche `main`, 37 commits, 206 tests automatisés qui passent. Le dépôt GitHub
(privé) est à jour.

## 1. Résumé

Le cœur du produit fonctionne de bout en bout : profil de marque, Brand Brief, génération de
3 variantes par réseau, bibliothèque avec versions, visuel du post, mots-clés et hashtags,
calendrier éditorial et export PDF/TXT. Cela correspond aux modules M1, M2, M3, M4, M8 et
M10 (en partie), plus une version de M7 réalisée autrement.

Une fonction absente de la conception a été ajoutée : la liaison d'un compte Instagram ou
d'une Page Facebook et la publication directe d'un contenu. Elle est codée et testée face à
de faux serveurs, mais pas encore essayée avec un vrai compte.

Restent non réalisés : le score de qualité (M5), les recommandations (M6) et le tableau de
bord (M9).

L'architecture a été simplifiée par rapport à la conception : interface Streamlit au lieu de
React, pas de file de tâches, pas de NLP local. En contrepartie, des éléments absents de la
conception ont été ajoutés : chaîne de secours entre fournisseurs de modèles, contrôle des
faits inventés, garde-fous de compte et de dépense, publication directe sur les réseaux, et
préparation de la production.

Rien n'est déployé en ligne. L'application tourne en local avec Docker Compose.

## 2. Avancement par module

| Module | Prévu | État | Ce qui existe |
|---|---|---|---|
| Comptes | Inscription, connexion JWT, rôles | Fait, sans les rôles | Voir section 5 pour les ajouts |
| M1 Profil d'entreprise | Marques, audiences, produits, Brand Brief | Fait | Le produit porte en plus ingrédients et points de vente |
| M2 Génération | Brief → 3 variantes | Fait | Variantes émotionnelle, informative, promotionnelle |
| M3 Adaptation plateformes | 5 plateformes | Fait, étendu | 7 plateformes : Pinterest et X ajoutés |
| M4 Hashtags et mots-clés | Extraction spaCy / KeyBERT, classification | Fait autrement | Bouton « Mots-clés » sur chaque post : jusqu'à 8 mots-clés et des hashtags classés (marque, produit, audience, tendance), proposés par le modèle, plafonnés par réseau et contrôlés contre la fiche produit. Pas de NLP local |
| M5 Content Analyzer | Score /100 sur 6 critères | Non fait | Table `quality_scores` créée, vide |
| M6 Recommandations | Recommandations, « Optimiser avec l'IA » | Non fait | Table `recommendations` créée, vide |
| M7 Visuels | Prompt d'image, API image, tâche asynchrone | Fait autrement | Voir section 4 |
| M8 Calendrier | Planification, statuts, planning automatique | Fait, sans planning automatique | Page Calendrier : date et heure de publication, statuts brouillon → validé → planifié → publié, vue du mois. La publication à l'heure dite n'est pas automatique |
| M9 Dashboard | Import CSV, CTR, engagement | Non fait | Table `performance_metrics` créée ; la page a été retirée du menu |
| M10 Historique | Versions, comparaison, recherche, export, campagnes | Partiel | Versions, édition manuelle, recherche, filtre par réseau, export PDF et TXT d'un contenu ou de toute la bibliothèque (rangé par réseau puis par angle). Pas de comparaison côte à côte, pas de campagnes |
| Publication directe | Non prévu | Fait, non essayé en réel | Voir section 5 |

La page Performances reste retirée de l'interface plutôt que d'afficher des données fictives.

## 3. Ce qui a changé dans l'architecture

| Sujet | Conception | Réalisé | Raison |
|---|---|---|---|
| Interface | React, Vite, Tailwind, TanStack Query | Streamlit (8 pages) | Un seul langage, pas de chaîne Node à maintenir |
| Tâches longues | Worker Celery ou ARQ, Redis, `job_id`, flux SSE | Appel synchrone : `/generate` renvoie directement les contenus | Une génération dure quelques secondes ; les réseaux sont traités en parallèle dans la requête, bornée à 120 s |
| Fournisseur de modèle | Une interface `LLMProvider`, un fournisseur | Chaîne de secours : Groq, puis Gemini 3.8 Flash, puis Gemini 3.5 Flash-Lite, puis OpenRouter si une clé est fournie | Les offres gratuites saturent ; l'ordre et les modèles se règlent dans `.env` |
| NLP local | spaCy, KeyBERT, Sentence Transformers | Aucun | M4 est confié au modèle de langage ; M5 n'est pas réalisé |
| Découpage backend | 10 packages métier | 5 packages : `auth`, `brands`, `content`, `calendar`, `social` | `content` regroupe génération, versions, bibliothèque, visuels, mots-clés et export |
| Modèle de données | 14 tables | 20 tables | 6 tables ajoutées : 3 de sécurité (codes e-mail, tentatives de connexion, sessions révoquées), `content_images`, `social_accounts` et `publications` ; 5 tables prévues existent mais restent vides |
| Température d'analyse | 0,2 | 0,3 | Réglage pour le Brand Brief |
| Limite d'usage | 30 générations par heure, plafond de jetons | 100 appels par utilisateur sur 24 h, plafond de dépense global de 2 $ par jour | Calculés depuis `llm_calls`, sans dépendance supplémentaire |
| Jeton de rafraîchissement | Cookie HttpOnly posé par l'API | Session gardée par un cookie de l'interface Streamlit | Conséquence du passage à Streamlit |
| Rôles | owner / editor | Un seul rôle | Pas de travail en équipe sur une marque pour l'instant |
| Recherche | Index plein texte | Recherche par motif sur accroche, corps et appel à l'action | Suffisant aux volumes actuels |
| Intégration continue | GitHub Actions | Aucune | Tests et lint lancés à la main |
| Déploiement | Vercel ou Netlify, Render ou VPS | Aucun | Compose de production et sauvegardes prêts, non mis en ligne |

Éléments de la conception respectés tels quels : passerelle IA unique, gabarits Jinja2
versionnés, sortie JSON validée par Pydantic avec un appel de réparation unique, journal
`llm_calls`, règles par plateforme dans `platform_rules.yaml`, données utilisateur délimitées
dans le prompt, isolation par marque avec tests d'accès croisé, mots de passe Argon2, jeton
d'accès de 15 minutes et rafraîchissement de 7 jours, faux fournisseur dans les tests.

Éléments de la passerelle non réalisés : cache des réponses, version du gabarit enregistrée
avec chaque résultat.

## 4. Visuels (M7) : réalisé autrement

| Sujet | Conception | Réalisé |
|---|---|---|
| Texte sur l'image | Écrit par le modèle d'image à partir d'un prompt | Dessiné par le serveur (Pillow) : marque, accroche, appel à l'action |
| Fond | Image générée | Dégradé aux couleurs de la marque par défaut ; image d'ambiance Cloudflare Workers AI si un compte est configuré |
| Formats | Carré, portrait, story | Un format par réseau, de 1200×600 à 1080×1920 |
| Exécution | Tâche asynchrone | Synchrone, quelques secondes |
| Stockage | Table `visuals`, URL d'image | Table `content_images`, image en base, une par contenu |

Le texte est dessiné par le serveur parce qu'un modèle d'image écrit mal, surtout en arabe,
et peut ajouter des mots absents de la fiche produit. Le fond Cloudflare n'a pas encore été
essayé avec un vrai compte.

## 5. Ajouts absents de la conception

- **Faits inventés.** Les prompts n'autorisent que les faits de la fiche produit et du profil
  de marque. Après génération, toute affirmation absente de la fiche (ingrédient, point de
  vente, certification, promesse santé, offre, prix, chiffre) est signalée « À vérifier avant
  publication ».
- **Darija.** Les mots mélangeant deux alphabets sont détectés et la variante est régénérée.
  La conception citait la darija comme risque ; c'est la parade mise en place.
- **Longueur.** Un texte trop long pour le réseau est raccourci par un second appel ; s'il
  dépasse encore, il est gardé avec un avertissement.
- **Limite par minute.** Quand un fournisseur annonce un délai court, la chaîne patiente et
  réessaie au lieu d'échouer.
- **Comptes.** Vérification de l'e-mail, mot de passe oublié, limite de tentatives de
  connexion, limite de 3 inscriptions par adresse IP sur 24 h, déconnexion révoquée côté
  serveur, suppression du compte et de toutes ses données, pages légales.
- **Production.** Compose séparé, API non exposée, documentation `/docs` fermée, secret JWT
  fort exigé, sauvegarde quotidienne de PostgreSQL avec test de restauration.
- **Publication directe.** La page Réseaux relie la marque à un compte Instagram
  professionnel (bouton « Se connecter avec Instagram », sans Page Facebook) ou à une Page
  Facebook. Le bouton « Publier » envoie ensuite le texte et l'image. Les jetons sont
  chiffrés en base, un texte portant des avertissements ne part qu'après confirmation, et
  chaque envoi est enregistré. L'activation demande une application déclarée chez Meta.
- **Comparaison des modèles.** Groq et Gemini comparés sur les mêmes demandes
  (`docs/comparaison-modeles.md`).

## 6. Tests et vérifications

| Prévu | Réalisé |
|---|---|
| Tests unitaires et d'intégration avec faux fournisseur | 206 tests, base PostgreSQL de test ; Meta et Instagram sont simulés par de faux serveurs |
| Jeu de 20 briefs de référence | Script `backend/scripts/eval_briefs.py` : rejoue 20 briefs, mesure le JSON valide et les dépassements de longueur |
| Bout en bout Playwright | Parcours joués à la main dans le navigateur pour chaque fonction, captures dans `docs/screenshots/` ; pas de suite automatisée dans le dépôt |
| Validation du score par annotateurs | Sans objet : le score n'est pas réalisé |

## 7. Position par rapport au plan en 6 sprints

| Sprint | Contenu | État |
|---|---|---|
| 1 Socle | Dépôt, Docker, comptes, données, CRUD | Fait (interface Streamlit au lieu du squelette React) |
| 2 Génération | Passerelle IA, variantes, plateformes, Brand Brief, Studio | Fait |
| 3 Analyse | M4, M5, M6 | M4 fait, M5 et M6 non commencés |
| 4 Gestion | M10, M8 | M8 fait, M10 fait sauf comparaison et campagnes |
| 5 Visuels et données | M7, planning automatique, M9 | M7 fait autrement, planning automatique et M9 non commencés |
| 6 Qualité | Sécurité, déploiement, documentation | Sécurité et documentation faites, déploiement préparé |

Le « cœur démontrable » de la conception (profil → génération → score) est démontrable
jusqu'à la génération ; le score manque.

## 8. Limites connues

- Avec les quotas gratuits, environ 3 réseaux par minute ; au-delà, la génération attend
  jusqu'à une minute et peut échouer si Gemini est saturé au même moment.
- Groq invente plus que Gemini ; ces cas sont signalés, pas empêchés.
- Le contrôle des faits ne couvre pas le Brand Brief.
- L'envoi d'e-mails n'a pas été essayé en réel : aucun SMTP n'est configuré.
- La publication directe et le fond d'image Cloudflare n'ont pas été essayés avec de vrais
  comptes. Les boutons de connexion restent grisés tant que l'application Meta n'est pas
  renseignée dans `.env`.
- Publier sur Instagram exige un serveur en ligne : Instagram télécharge l'image depuis
  Internet. Le compte doit être professionnel.
- Le calendrier ne publie pas tout seul à l'heure prévue.
- Un test automatisé a échoué une fois sur plusieurs passes complètes, sans se reproduire ;
  la cause n'est pas identifiée.
- Pas de filtre de modération, prévu dans les risques de la conception.

## 9. Reste à faire

Pour atteindre le périmètre de la conception, par ordre de valeur :

1. Score de qualité et recommandations (M5, M6), qui forment la différence annoncée du produit.
2. Essai réel de la publication : créer l'application Meta, relier un compte, publier un post.
3. Publication automatique à l'heure planifiée et planning automatique (M8).
4. Comparaison de versions et campagnes (M10).
5. Import CSV et tableau de bord (M9).
6. Intégration continue.

Avant une mise en ligne : validation de l'application par Meta, SMTP, variables `LEGAL_*`, HTTPS avec proxy, sauvegardes hors du
serveur, suppression des comptes de test, quota payant ou clé OpenRouter, relecture juridique.
