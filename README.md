# MarketGen AI

Plateforme SaaS qui génère, analyse et optimise du contenu marketing avec l'IA.

- **Phase 1 — socle** : API, schéma de données complet, authentification, marques,
  interface au niveau d'un produit SaaS.
- **Phase 2 — IA** : analyse du profil de marque (Brand Brief), génération de contenu
  par plateforme en trois variantes, score par version, conseils et réécriture ciblée.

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

> Captures prises dans l'application réelle le 12 décembre 2026 (compte et marque de
> démonstration). Les textes sont de vraies réponses des modèles : Studio en français et
> en darija par Groq (`openai/gpt-oss-120b`, premier de la chaîne). Les encadrés rouges
> « À vérifier avant publication » signalent ce que le texte affirme sans que cela figure
> dans la fiche produit. Les captures Marques, Brand Brief (rédigé par Gemini
> `gemini-3.8-flash`), assistant et mobile datent du 11 décembre.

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

Parcours type : créer un compte, saisir le code reçu par e-mail (sans SMTP, en
développement, il est écrit dans les logs : `docker compose logs api | grep -A4 "E-mail non
envoyé"`), créer une marque avec l'assistant, cliquer sur
**Analyser mon profil** (page Marques), ajouter un produit (bénéfices, ingrédients,
points de vente, prix), puis ouvrir le **Studio** : la section **Générer du contenu**
demande un sujet, un ou plusieurs réseaux, un ton et une langue, et affiche trois
variantes par réseau juste en dessous (accroche, texte, appel à l'action, hashtags,
compteur de caractères, bouton « Copier » en un clic). Ce que le texte affirme sans que
cela figure dans la fiche produit est signalé par « À vérifier avant publication ».
Les contenus générés se retrouvent dans la **Bibliothèque**. Le parcours complet est
illustré dans [docs/screenshots/parcours-studio/](docs/screenshots/parcours-studio/).

Après une mise à jour du code, relancer les conteneurs pour voir la dernière version
(l'interface en cours d'exécution peut continuer à servir d'anciennes pages) :

```bash
docker compose up -d --build
docker compose restart streamlit
```

### Variables d'environnement

| Variable | Rôle |
| --- | --- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Compte et base créés par le service `db` |
| `DATABASE_URL` | Connexion du backend (`postgresql+asyncpg://…`), cohérente avec les trois valeurs ci-dessus |
| `JWT_SECRET` | Clé de signature des jetons. Générez-la : `python -c "import secrets; print(secrets.token_hex(32))"` |
| `GEMINI_API_KEY` | Clé de l'API Google Gemini, obligatoire. À créer sur [Google AI Studio](https://aistudio.google.com/apikey). Lue uniquement par le service `api` |
| `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` | Modèle Gemini (`gemini-3.8-flash`) et son repli (`gemini-3.5-flash-lite`). `gemini-4-hydrogen` n'est plus dans la chaîne par défaut (20 requêtes par jour en gratuit) ; il se remet ici si la facturation est activée |
| `LLM_PROVIDER_ORDER` | Ordre de la chaîne de secours, par défaut `groq,gemini,openrouter` |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | Facultatif : fond d'ambiance par IA pour les visuels de post (Cloudflare Workers AI). Vides : fond aux couleurs de la marque |
| `CLOUDFLARE_IMAGE_MODEL` | Modèle d'image, par défaut `@cf/black-forest-labs/flux-1-schnell` |
| `APP_TIMEZONE` | Fuseau des dates du calendrier et des exports, par défaut `Africa/Casablanca` |
| `META_APP_ID`, `META_APP_SECRET`, `META_REDIRECT_URI` | Facultatif : application Meta pour publier sur Facebook et Instagram. Vides : publication directe désactivée |
| `META_LOGIN_CONFIG_ID` | Pour Facebook Login for Business, identifiant de la configuration qui définit les autorisations. Laissez ce champ vide pour Facebook Login classique. |
| `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_REDIRECT_URI` | Facultatif : connexion directe avec un compte Instagram, sans Page Facebook. Vides : bouton « Se connecter avec Instagram » grisé |
| `PUBLIC_API_URL` | Adresse publique de l'API en HTTPS ; obligatoire pour publier sur Instagram |
| `GROQ_API_KEY`, `GROQ_BASE_URL`, `GROQ_MODEL` | Fournisseur de secours Groq (API compatible OpenAI). Clé vide = ignoré |
| `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL`, `OPENROUTER_MODEL` | Fournisseur de secours OpenRouter (modèle « :free » à choisir). Clé ou modèle vide = ignoré |
| `AI_DAILY_CALL_LIMIT` | Appels au modèle autorisés par utilisateur sur 24 h glissantes (`100` ; `0` = illimité) |
| `AI_DAILY_BUDGET_USD` | Plafond global : coût estimé de tous les appels sur 24 h (`2` ; `0` = illimité) |
| `GEMINI_THINKING_LEVEL`, `LLM_ATTEMPT_TIMEOUT_SECONDS`, `LLM_TIMEOUT_SECONDS` | Facultatifs : profondeur de réflexion (`low`), délai d'un essai chez un fournisseur (`40`), délai total d'une génération (`120`) |
| `ENVIRONMENT` | `development` ou `production` (envoi d'e-mails exigé, `JWT_SECRET` fort exigé) |
| `EMAIL_VERIFICATION_REQUIRED`, `SIGNUP_LIMIT_PER_IP` | Vérification de l'adresse e-mail (`true`) ; comptes créés par adresse IP sur 24 h (`3`) |
| `LOGIN_MAX_ATTEMPTS`, `LOGIN_WINDOW_MINUTES` | Échecs de connexion tolérés (`5`) sur la fenêtre (`15` minutes) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Envoi des codes par e-mail. Sans `SMTP_HOST`, en développement, le message est écrit dans les logs |
| `ENABLE_DOCS` | `true` pour ouvrir `/docs` (développement uniquement) |
| `SESSION_COOKIE_DAYS` | Durée de la session sur un navigateur (`7` jours) |
| `LEGAL_*` | Identité de l'éditeur et de l'hébergeur affichée dans les pages légales (voir `.env.example`) |
| `STREAMLIT_BIND`, `STREAMLIT_PORT`, `BACKUP_TIME`, `BACKUP_RETENTION_DAYS`, `BACKUP_DIR` | Production uniquement (voir « Production ») |
| `API_URL` | Adresse du backend vue par Streamlit (`http://api:8000` dans Docker) |

Aucun secret n'est écrit dans le code ; `.env` est ignoré par Git. Après avoir modifié
`.env`, relancez `docker compose up -d` pour que le service `api` relise la configuration.

## Comptes et sécurité

- **Vérification de l'adresse e-mail.** L'inscription envoie un code à 6 chiffres (30 minutes,
  5 essais, 5 codes par jour, seule l'empreinte est stockée). Tant que l'adresse n'est pas
  vérifiée, les routes qui appellent le modèle répondent 403.
- **Limite d'inscriptions** par adresse IP (`SIGNUP_LIMIT_PER_IP` sur 24 h) et **limite de
  tentatives de connexion** : après 5 échecs en 15 minutes pour un couple (e-mail, IP), la
  connexion est refusée (429), même avec le bon mot de passe. L'adresse IP du visiteur est
  transmise à l'API par Streamlit (`X-Forwarded-For`).
- **Plafond de dépense.** `AI_DAILY_BUDGET_USD` borne le coût estimé de tous les appels sur
  24 h ; `AI_DAILY_CALL_LIMIT` borne chaque utilisateur.
- **Mot de passe oublié.** Code par e-mail, réponse identique que le compte existe ou non ;
  le changement ferme les sessions ouvertes avant.
- **Session.** Un cookie `mg_session` (jeton de rafraîchissement, `SameSite=Strict`, `Secure`
  en HTTPS) garde la session après un rechargement de la page ; la déconnexion l'efface.
- **API non publiée.** Seule l'interface est exposée ; `/docs` et `/openapi.json` sont fermés.
- **Pages légales.** Mentions légales, politique de confidentialité, CGU et contact sont
  accessibles sans connexion ; l'identité de l'éditeur vient des variables `LEGAL_*`.

## Production

```bash
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
```

**Secret des jetons.** En production, `JWT_SECRET` doit être une valeur aléatoire d'au
moins 32 caractères (le démarrage est refusé sinon). Pour en générer un sans l'afficher :

```bash
python -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(64))" > .env.production
```

Copiez la ligne obtenue dans le `.env` du serveur. `.env.production` est ignoré par Git.
Changer ce secret déconnecte toutes les sessions ouvertes.

`docker-compose.prod.yml` diffère du fichier de développement : le code est dans les images
(aucun dossier monté, pas de `--reload`), `ENVIRONMENT=production`, et seule l'interface est
publiée, sur `127.0.0.1:8501` par défaut. **Le HTTPS est assuré par le proxy de l'hébergeur**
(ou Caddy / nginx sur le serveur), qui relaie vers ce port, WebSocket compris.

Le service `backup` (`ops/backup/`) fait un `pg_dump` chaque jour à `BACKUP_TIME` (UTC) dans
`BACKUP_DIR`, garde `BACKUP_RETENTION_DAYS` jours, puis **restaure la sauvegarde dans une base
temporaire** pour vérifier qu'elle est utilisable. À la main :

```bash
docker compose -f docker-compose.prod.yml exec backup backup.sh         # sauvegarder
docker compose -f docker-compose.prod.yml exec backup restore_test.sh   # tester la restauration
docker compose -f docker-compose.prod.yml logs backup                   # dernier résultat
```

Les sauvegardes restent sur le serveur : recopiez `BACKUP_DIR` vers un autre stockage.

## Couche IA

Tout passe par `backend/app/ai/` :

- `providers.py` — interface `LLMProvider.complete(messages, temperature, max_tokens,
  json_schema)` qui renvoie `LLMResult(text, prompt_tokens, completion_tokens, model,
  provider)`. `GeminiProvider` appelle l'API Gemini avec le SDK officiel `google-genai` ;
  `GenericOpenAIProvider` appelle tout service compatible OpenAI (Groq, OpenRouter).
  `ProviderChain` les essaie dans l'ordre de `LLM_PROVIDER_ORDER`, par défaut **Groq →
  Gemini → Gemini de repli → OpenRouter** (choix expliqué dans
  [docs/comparaison-modeles.md](docs/comparaison-modeles.md)) : elle passe au suivant sur un 429, un 503 ou un délai dépassé, et met de côté
  pendant deux minutes un fournisseur qui vient d'échouer. Le fournisseur et le modèle qui
  ont répondu sont journalisés dans `llm_calls`.
- `quota.py` — garde-fous vérifiés avant chaque appel : adresse e-mail vérifiée, plafond
  global de dépense (`AI_DAILY_BUDGET_USD`), limite par utilisateur (`AI_DAILY_CALL_LIMIT`),
  calculés sur le journal `llm_calls` ; au-delà, les routes IA répondent 429.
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
en parallèle (`asyncio.gather`), le tout borné à 120 s. Chaque appel renvoie 3 variantes
(`emotional`, `informative`, `promotional`). Si un texte dépasse sa limite, une version
raccourcie est demandée **une fois** ; un dépassement qui subsiste est conservé et
signalé (`warnings`) plutôt que tronqué. De même, un mot qui mélange deux alphabets
(« بريتuel », fréquent en darija) déclenche **une** régénération de la variante ; s'il
subsiste, il est signalé.

À savoir :

- **Température.** Les modèles Gemini 4 ignorent le paramètre `temperature` et l'API
  annonce qu'elle le refusera : `GeminiProvider` ne le transmet pas. La profondeur se
  règle par `GEMINI_THINKING_LEVEL`.
- **Erreurs.** Clé absente ou refusée (503), quota Gemini ou limite d'usage dépassés
  (429), Gemini indisponible (503), délai dépassé (504), réponse vide ou bloquée (502) :
  chaque cas renvoie un message en français affiché tel quel dans l'interface. Un 429,
  un 503 ou un délai dépassé font passer au fournisseur suivant de la chaîne.
- **Quotas gratuits.** `gemini-4-hydrogen` et `gemini-3.8-flash` sont limités à
  20 requêtes par jour sur le palier gratuit (messages de l'API, décembre 2026). Groq
  (1 000 requêtes et 200 000 jetons par jour) est donc essayé en premier, Gemini ensuite.
- **Faits inventés.** Les prompts n'admettent que les faits de la fiche produit et du
  profil de marque, et `app/ai/facts.py` relit chaque texte : ingrédients, lieux de vente,
  certifications, promotions, promesses médicales, devise et chiffres absents des données
  saisies sont affichés sous « À vérifier avant publication ». C'est un lexique, pas une
  preuve : la relecture humaine reste nécessaire.
- **Coût.** `llm_calls.cost` est estimé avec les prix publics de l'offre payante
  (`PRICES_PER_MTOK` dans `providers.py`) ; sur l'offre gratuite, rien n'est facturé.
- **Délais.** Un essai chez un fournisseur est borné à 40 s, une génération complète à
  120 s. `llm_calls.latency_ms` inclut le temps perdu sur les fournisseurs en échec.
- **Migrations.** 0004 : fournisseur dans `llm_calls` ; 0005 : vérification d'e-mail et
  codes ; 0006 : échecs de connexion ; 0007 : date de changement du mot de passe. 0003 ajoute `briefs.tone` (ton choisi pour une génération). 0002 :
  `content_versions` gagne `hook` et `extras` (objet et aperçu de
  l'e-mail, scènes TikTok), absents du schéma initial.

### Score de qualité éditoriale (M5)

Dans le Studio ou la Bibliothèque, ouvrez **Qualité** sous une publication pour consulter
sa note sur 100 et les justifications. La clarté et la pertinence pour la cible valent
20 points chacune. La cohérence avec la marque, l’appel à l’action, la lisibilité et
l’adaptation à la plateforme valent 15 points chacun. Ce score ne prédit pas les résultats
de la publication. Le Studio indique le meilleur score uniquement si les trois variantes
du même réseau sont comparables et qu’une seule arrive en tête.

Chaque nouvelle version reçoit une note locale. Le Studio demande aussi une évaluation
IA par plateforme en regroupant les variantes dans un seul appel, hors éventuelle tentative
de correction. Pour chaque critère, les règles comptent pour 40 % et l’avis de l’IA pour
60 %. Si le délai ou le quota est épuisé, ou si l’analyse échoue, la note locale reste
disponible sur 100. Après une modification manuelle, **Compléter avec l’IA** permet
d’ajouter cette évaluation. L’historique conserve la note de chaque version.

L’API renvoie `version.quality_score`. Le paramètre `?analyze=true` active l’évaluation
IA sur les routes de génération et de régénération. La route
`POST /versions/{id}/analyze` évalue une version précise et réutilise le résultat
s’il existe déjà pour ce barème. Les anciennes versions sans note renvoient `null`
jusqu’à leur première évaluation.

### Recommandations et optimisation (M6)

Dans le Studio ou la Bibliothèque, ouvrez **Recommandations** sous le texte. Chaque
critère qui obtient moins de 60 % de ses points reçoit un conseil. La priorité est
haute sous 40 % et moyenne entre 40 % inclus et 60 % exclus. La lecture des conseils
ne consomme aucun appel IA.

Sélectionnez les points à retravailler, puis cliquez sur **Optimiser avec l’IA**.
Si vous choisissez uniquement l’appel à l’action, les autres champs restent intacts.
La réécriture crée une nouvelle version et conserve le texte d’origine dans
**Historique**. L’interface compare les notes seulement si le barème et la méthode
coïncident. L’amélioration de la note n’est pas garantie.

Une note locale entraîne une nouvelle évaluation locale. Après une note hybride,
l’application tente aussi de faire évaluer la réécriture par l’IA dans la limite du
temps et du quota disponibles. Si la réécriture échoue ou si quelqu’un modifie le texte
entre-temps, l’application conserve la version courante.

L’API inclut les conseils dans `version.quality_score.recommendations`. Pour cibler
un seul critère, envoyez par exemple `{"categories":["cta"]}` à
`POST /versions/{id}/optimize`. Sans corps, tous les conseils en attente sont retenus.

### Visuel du post

Chaque contenu a un bouton **Créer l'image** (Studio et Bibliothèque). L'image est au
format du réseau (Instagram 1080×1350, TikTok 1080×1920, Pinterest 1000×1500, Facebook
1200×630, LinkedIn 1200×627, X 1200×675, e-mail 1200×600) et se télécharge en PNG.

- **Le texte est dessiné par le serveur** (Pillow, polices Noto) : nom de la marque,
  accroche et appel à l'action de la version courante, en latin comme en arabe (lettres
  liées, droite à gauche). Aucun modèle d'image n'écrit de texte : pas de mot inventé ni
  de lettres déformées.
- **Fond par défaut : dégradé aux couleurs tirées du nom de la marque.** Aucun service
  extérieur, aucun quota, aucune clé.
- **Fond d'ambiance par IA, facultatif** : avec `CLOUDFLARE_ACCOUNT_ID` et
  `CLOUDFLARE_API_TOKEN`, le fond est demandé à Cloudflare Workers AI (10 000 « neurons »
  gratuits par jour). Si le service échoue ou si le quota est épuisé, le dégradé de marque
  est utilisé et l'interface le dit. Ce fond est une illustration, pas une photo du
  produit : l'interface le rappelle. Chaque appel est journalisé (`post_image`) et compte
  dans la limite quotidienne par utilisateur.
- Après une modification ou une régénération du texte, **Refaire l'image** la met à jour.

![Image créée depuis la Bibliothèque](docs/screenshots/visuel/bibliotheque-image.png)

### Mots-clés et hashtags d'un post

Le bouton **Mots-clés** d'un contenu demande au modèle les mots-clés du post et des
hashtags classés en trois familles (marque, niche, général), sans doublon et plafonnés au
maximum du réseau (`platform_rules.yaml`). Les propositions sont gardées avec la version,
passent par le contrôle des faits, et **Appliquer au post** crée une nouvelle version. Les
e-mails n'ont pas de hashtags.

### Calendrier

Le bouton **Planifier** d'un contenu lui donne une date de publication ; la page
**Calendrier** montre le mois, les publications et leur répartition par pilier (promotion,
pédagogie, engagement). Une entrée suit le parcours brouillon → validé → planifié →
publié : un brouillon ne peut pas être planifié sans validation par une personne. Le
calendrier ne publie rien tout seul. Les heures sont saisies dans le fuseau `APP_TIMEZONE`.

![Calendrier](docs/screenshots/calendrier.png)

### Export PDF et TXT

**Exporter** télécharge un contenu en PDF ou en texte brut. Dans la Bibliothèque,
**Exporter ces contenus** produit un seul fichier pour tous les contenus affichés (filtre
compris), rangés par réseau puis par angle, avec les avertissements « À vérifier avant
publication ». Le PDF inclut les images déjà créées et met en forme l'arabe de droite à
gauche.

### Publication directe sur Facebook et Instagram

La page **Réseaux** propose une carte par réseau, chacune avec son bouton de connexion.
Le bouton **Publier** d'un contenu Facebook ou Instagram envoie ensuite la version courante.

- **Se connecter avec Instagram** : l'utilisateur s'identifie sur instagram.com avec son
  compte professionnel (Business ou Créateur) et le compte est relié à la marque, sans Page
  Facebook. Renseignez `INSTAGRAM_APP_ID` et `INSTAGRAM_APP_SECRET` depuis la rubrique
  Instagram de votre application Meta, puis déclarez l’adresse de retour indiquée dans
  **Réseaux**. L’application tente de prolonger le jeton à l’approche de son échéance.
- **Se connecter avec Facebook** : relie une Page et, s'il existe, le compte Instagram
  professionnel relié à cette Page.
- Aucun mot de passe Instagram ou Facebook n'est saisi dans MarketGen AI. Tant qu'une
  connexion n'est pas renseignée dans `.env`, son bouton reste grisé.
- Pour Facebook, renseignez `META_APP_ID` et `META_APP_SECRET`. Déclarez dans Meta
  l’URI de redirection affichée dans **Réseaux**. Le compte doit pouvoir gérer
  [la Page choisie](https://www.postman.com/meta/facebook/request/bqfxwbp/get-access-tokens-of-pages-you-manage).
  La liste exclut les Pages pour lesquelles Meta ne renvoie pas de jeton d’accès.
- **Facebook** : texte seul, ou texte et image si l'image du contenu existe.
- **Instagram** exige une image. Le lien JPEG signé reste accessible pendant 20 minutes
  au maximum et devient inutilisable si le visuel est remplacé. Configurez
  `PUBLIC_API_URL` en production ou le relais local décrit ci-dessous.
- Si la version a changé depuis la relecture, rouvrez le contenu avant l’envoi.
  Si l’image appartient à une ancienne version, vérifiez l’aperçu puis confirmez son
  utilisation ou refaites le visuel. Les jetons Meta sont chiffrés en base et chaque
  réseau peut être délié séparément.
- Une entrée de calendrier « planifiée » passe à « publiée » quand son contenu est publié.
- Les tests automatisés simulent les réponses de Meta. Une connexion réelle nécessite
  l’autorisation de la personne qui gère le compte.

#### Relier les comptes depuis localhost

Laissez l’interface et l’API privées. Le relais permet le retour de connexion vers
`http://localhost:8501/Reseaux`, la lecture des JPEG signés et le contrôle `/health`.
Ouvrez MarketGen AI avec **localhost**, sur le même PC et dans le même navigateur
pendant tout le parcours. Les identifiants de l’application restent dans le fichier
`.env` du serveur. Ne partagez ni les secrets ni les adresses de retour contenant un code.

1. Lancez le projet avec le relais depuis la racine du dépôt, après la configuration
   initiale décrite dans [Démarrage](#démarrage).

   ```sh
   docker compose -f docker-compose.yml -f docker-compose.social.yml up -d --build
   ```

   Si vous lancez déjà FastAPI sur le port 8000 et Streamlit sur le port 8501 sans
   Docker, ouvrez un terminal dans `backend` et lancez seulement le relais.

   ```sh
   python -m uvicorn app.social_proxy:app --host 127.0.0.1 --port 8080 --no-access-log
   ```

2. Vérifiez que [le relais local](http://127.0.0.1:8080/health) indique
   `marketgen-social`. Pour un essai, utilisez par exemple
   [Quick Tunnels de Cloudflare](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
   avec la commande suivante. Gardez le terminal ouvert. Dirigez le tunnel uniquement
   vers le port du relais, jamais vers PostgreSQL, Streamlit ou l’API complète.

   ```sh
   cloudflared tunnel --url http://127.0.0.1:8080
   ```

3. Dans le fichier `.env` chargé par l’API, définissez `SOCIAL_PUBLIC_URL` avec
   l’origine HTTPS obtenue, sans chemin. Avec Compose, utilisez le fichier à la racine.
   Renseignez `META_APP_ID` et `META_APP_SECRET` pour une Page Facebook, ou
   `INSTAGRAM_APP_ID` et `INSTAGRAM_APP_SECRET` pour une connexion Instagram directe.
   Les deux connexions peuvent coexister. Relancez FastAPI ou recréez son conteneur.

   ```sh
   docker compose -f docker-compose.yml -f docker-compose.social.yml up -d --force-recreate api
   ```

4. Dans **Réseaux → Configuration Meta**, copiez l’adresse de retour affichée
   (`https://<hôte-du-tunnel>/Reseaux`) dans les URI de redirection de chaque connexion
   utilisée sur [Meta for Developers](https://developers.facebook.com/apps/). Cette option
   remplace les deux adresses de retour et la base des images pendant les essais.
   Vérifiez que l’adresse publique suivie de `/health` répond aussi depuis Internet.
   Si le tunnel change d’adresse, répétez les étapes 3 et 4.

5. Sélectionnez la marque, connectez le compte puis choisissez la Page si nécessaire.
   Revenez dans **Réseaux** et cliquez sur **Actualiser**. Dans **Studio** ou
   **Bibliothèque**, vérifiez la destination et le visuel avant **Publier maintenant**.
   Ce dernier bouton envoie réellement la publication. Fermez le tunnel à la fin des essais.

En production, laissez `SOCIAL_PUBLIC_URL` vide et configurez les URL permanentes
`META_REDIRECT_URI`, `INSTAGRAM_REDIRECT_URI` et `PUBLIC_API_URL` selon les réseaux utilisés.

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
docker compose exec api pytest          # 206 tests
docker compose exec api alembic check   # les modèles et les migrations sont alignés
ruff check .                            # depuis la racine (pip install ruff)
```

Les tests s'exécutent contre PostgreSQL (types `ARRAY`, `JSONB`, `ENUM`), dans une base
dédiée `<POSTGRES_DB>_test` créée automatiquement ; vos données ne sont pas touchées.
**Aucun test n'appelle Gemini** : ils injectent un double de test (`tests/fakes.py`),
qui ne fait pas partie de l'application.

Ils couvrent l'authentification et les marques (phase 1), puis : validation des schémas,
réparation d'un JSON invalide (une seule tentative), respect des longueurs et
raccourcissement, journal `llm_calls`, délai dépassé, versions (régénération, édition
manuelle), filtres de la bibliothèque, isolation entre marques et entre utilisateurs ;
la chaîne de secours et les fournisseurs compatibles OpenAI ; la vérification d'e-mail, les
limites d'inscription et de connexion, le plafond de dépense, le mot de passe oublié.

## Architecture

```
marketgen-ai/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/            config, database, security, mailer, network, enums, planned_models
│   │   ├── ai/              providers, gateway, quota, rules, errors, platform_rules.yaml, prompts/
│   │   └── modules/
│   │       ├── auth/        router, service, schemas, models
│   │       ├── brands/      marques, audiences, produits, analyse du profil (M1)
│   │       └── content/     briefs, génération (M2/M3), versions, bibliothèque
│   ├── alembic/             0001 : les 14 tables · 0002 à 0007 : voir « Migrations »
│   ├── scripts/             eval_briefs.py
│   └── tests/
├── streamlit_app/
│   ├── Home.py
│   ├── pages/               1_Connexion, 2_Marques, 3_Studio, 4_Bibliotheque, 5_Informations_legales, 6_Mon_compte
│   ├── ui/                  theme, styles.css, components, content_view, shell, legal, constants
│   ├── assets/logo.svg
│   └── api_client.py
├── ops/backup/              sauvegarde quotidienne de PostgreSQL et test de restauration
├── docker-compose.yml       développement
├── docker-compose.prod.yml  production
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
| POST | `/auth/verify-email`, `/auth/resend-verification` | Code à 6 chiffres reçu par e-mail |
| POST | `/auth/forgot-password`, `/auth/reset-password` | Mot de passe oublié |
| GET | `/auth/me` | Utilisateur courant |
| POST | `/auth/logout` | Déconnexion : la session est révoquée côté serveur, ses jetons d'accès et de rafraîchissement sont refusés dès cet instant (table `revoked_sessions`) |
| POST | `/auth/delete-account` | Suppression du compte et de toutes ses données, après confirmation par mot de passe (page « Mon compte ») |
| GET, POST | `/brands` | Liste, création (avec audiences initiales facultatives) |
| GET | `/brands/stats` | Compteurs de l'accueil |
| GET, PATCH, DELETE | `/brands/{brand_id}` | |
| CRUD | `/brands/{brand_id}/audiences`, `/brands/{brand_id}/products` | |
| POST | `/brands/{brand_id}/analyze` | M1 — produit et enregistre le Brand Brief |
| POST | `/brands/{brand_id}/briefs` | Crée un brief |
| POST | `/briefs/{brief_id}/generate` | 3 variantes par plateforme du brief |
| GET | `/brands/{brand_id}/contents?platform=&q=` | Bibliothèque (version courante) |
| GET | `/contents/{id}/versions` | Historique |
| POST | `/versions/{id}/analyze` | M5 — évaluation éditoriale sur 100 pour cette version |
| GET | `/versions/{id}/recommendations` | M6 — conseils classés par priorité |
| POST | `/versions/{id}/optimize` | M6 — réécriture ciblée de la version courante |
| POST | `/contents/{id}/regenerate` | Nouvelle version générée de la même variante |
| POST | `/contents/{id}/image` | Crée ou refait le visuel du contenu (`background` : `auto` ou `template`) |
| GET | `/contents/{id}/image` | Visuel en PNG ; `/image/info` pour ses dimensions et son état |
| POST | `/contents/{id}/keywords` | Mots-clés et hashtags proposés pour la version courante |
| GET | `/contents/{id}/export?format=pdf` (ou `txt`) | Export d'un contenu ; `/brands/{id}/contents/export` pour la Bibliothèque |
| GET / POST | `/brands/{id}/calendar` | Entrées du calendrier (`from`, `to`) ; planifier un contenu |
| PATCH / DELETE | `/calendar/{id}` | Changer la date, le pilier ou le statut ; retirer du calendrier |
| GET / DELETE | `/brands/{id}/social` | État des liaisons Facebook / Instagram ; délier (`?network=` pour un seul réseau) |
| GET | `/brands/{id}/social/connect-url` | Adresse de connexion (`?network=facebook` ou `instagram`) |
| POST | `/social/callback`, `/brands/{id}/social/page` | Fin de la connexion ; choix de la Page |
| POST | `/contents/{id}/publish` | Publie sur Facebook ou Instagram ; `/publications` pour l'historique |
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
- **Session** : les jetons vivent dans `st.session_state` ; un cookie `mg_session` permet
  de rouvrir la session après un rechargement de la page (F5).
- Le calendrier éditorial et les performances ne sont pas développés : ils n'apparaissent
  ni dans la navigation ni sur l'accueil.
