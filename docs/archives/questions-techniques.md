# MarketGen AI — Questions techniques et réponses

**Préparation de la soutenance, 17 décembre 2026.** Les réponses décrivent l'état réel du code :
branche `main`, 39 commits, 207 tests automatisés, 20 tables, 14 migrations.

## 1. Le projet en une minute

MarketGen AI est une application web qui aide une petite entreprise à produire ses publications
marketing. L'utilisateur décrit sa marque, ses produits et son audience, puis demande un
contenu. L'application génère 3 variantes par réseau social, les adapte à 7 plateformes, crée
le visuel du post, propose mots-clés et hashtags, planifie la publication dans un calendrier,
exporte en PDF ou TXT, et peut publier sur Facebook et Instagram.

| Couche | Technologie |
|---|---|
| Interface | Streamlit 1.67 (8 pages) |
| API | FastAPI, Python 3.11, Pydantic 2 |
| Données | PostgreSQL 16, SQLAlchemy 2 asynchrone, Alembic |
| IA | Groq, Gemini, OpenRouter derrière une passerelle unique |
| Exécution | Docker Compose : 3 services (`db`, `api`, `streamlit`) |
| Qualité | pytest (207 tests), ruff |

## 2. Architecture

**Pourquoi séparer l'API et l'interface ?**
L'interface ne contient aucune règle métier ni aucune clé : elle appelle l'API par HTTP. Les
clés des modèles restent côté serveur et ne passent jamais par le navigateur. L'interface peut
être remplacée (par React, par une application mobile) sans toucher au reste.

**Pourquoi Streamlit et pas React, prévu dans la conception ?**
Pour n'avoir qu'un seul langage, Python, et pas de chaîne Node à maintenir. Le prix à payer :
Streamlit relance le script de la page à chaque action, il est moins souple pour une interface
très interactive, et la session est gardée par un cookie de l'interface. C'est un choix de
délai, pas un choix définitif.

**Pourquoi FastAPI ?**
Il est asynchrone, ce qui convient à une application qui passe son temps à attendre des
réponses de modèles. Il valide les entrées et sorties avec Pydantic et produit la
documentation de l'API automatiquement.

**Pourquoi PostgreSQL ?**
Les données sont relationnelles : un utilisateur a des marques, une marque a des produits et
des briefs, un brief a des contenus, un contenu a des versions. PostgreSQL apporte les clés
étrangères, les suppressions en cascade et les colonnes JSON pour les parties souples.

**Comment le code du serveur est-il découpé ?**
En 5 modules métier : `auth`, `brands`, `content`, `calendar`, `social`. Chacun a son routeur,
son service, ses modèles et ses schémas. Un dossier `ai` regroupe tout ce qui touche aux
modèles de langage.

**Pourquoi pas de file de tâches (Celery, Redis), prévue dans la conception ?**
Une génération dure quelques secondes. Les réseaux demandés sont traités en parallèle dans la
même requête. Une file de tâches aurait ajouté deux services pour un gain faible à ce volume.
Elle deviendra nécessaire pour la publication automatique à l'heure planifiée.

## 3. Intelligence artificielle

**Quel modèle utilisez-vous, et pourquoi plusieurs ?**
Les offres gratuites saturent vite. L'application utilise donc une chaîne de secours : Groq
d'abord (modèle `openai/gpt-oss-120b`), puis Gemini 3.8 Flash, puis Gemini 3.5 Flash-Lite,
puis OpenRouter si une clé est fournie. L'ordre et les noms des modèles se règlent dans le
fichier `.env`, sans modifier le code.

**Que se passe-t-il quand un fournisseur refuse la demande ?**
S'il annonce un délai court (limite par minute), la chaîne attend et réessaie, dans la limite
de 75 secondes. Sinon elle passe au fournisseur suivant. Avec les quotas gratuits, cela
représente environ 3 réseaux par minute.

**Comment garantissez-vous que la réponse du modèle est exploitable ?**
Le modèle doit répondre en JSON selon un schéma. La réponse est validée par Pydantic. Si elle
est invalide, un seul appel de réparation est fait ; s'il échoue aussi, l'utilisateur reçoit
une erreur claire plutôt qu'un contenu cassé.

**Comment sont écrits les prompts ?**
Ce sont des gabarits Jinja2 versionnés dans le dépôt (`generate_post.v1.j2`,
`brand_brief.v1.j2`, `shorten_post.v1.j2`, `keywords_hashtags.v1.j2`). Les règles communes
sont dans des fichiers partagés. Les règles de chaque plateforme (longueurs, nombre de
hashtags, ton) sont dans `platform_rules.yaml` : elles sont injectées dans le prompt, puis
servent à contrôler le résultat.

**Pourquoi deux températures ?**
0,8 pour la création, afin d'obtenir des variantes différentes ; 0,3 pour l'analyse (Brand
Brief, mots-clés, raccourcissement), afin d'obtenir un résultat stable.

**Comment évitez-vous que le modèle invente des faits (hallucinations) ?**
En deux temps. Le prompt n'autorise que les faits de la fiche produit et du profil de marque.
Puis, après génération, le serveur compare le texte à la fiche : tout ingrédient, point de
vente, certification, promesse santé, prix ou chiffre absent est signalé « À vérifier avant
publication ». Ces cas sont signalés, pas empêchés : la décision reste à l'humain.

**Et l'injection de prompt ?**
Les données saisies par l'utilisateur sont placées dans une zone délimitée du prompt et
présentées au modèle comme des données, pas comme des consignes.

**Comment gérez-vous l'arabe et la darija ?**
Le modèle mélange parfois deux alphabets dans un même mot. Ces mots sont détectés et la
variante est régénérée. Pour l'image et le PDF, le texte arabe est mis en forme de droite à
gauche avec les polices Noto.

**Combien cela coûte-t-il, et comment le contrôlez-vous ?**
Chaque appel est enregistré dans la table `llm_calls` (tâche, modèle, jetons, coût estimé,
durée). Deux plafonds en découlent : 100 appels par utilisateur sur 24 heures et 2 dollars de
dépense globale par jour. Au-delà, plus aucun appel n'est lancé.

**Pourquoi le texte de l'image est-il dessiné par le serveur et non par un modèle d'image ?**
Un modèle d'image écrit mal, surtout en arabe, et peut ajouter des mots absents de la fiche.
Le serveur dessine donc lui-même la marque, l'accroche et l'appel à l'action avec Pillow, sur
un dégradé aux couleurs de la marque. Un fond généré par Cloudflare Workers AI est possible
en option.

## 4. Sécurité

**Comment sont protégés les mots de passe et les sessions ?**
Les mots de passe sont hachés avec Argon2. La session repose sur un jeton JWT d'accès de
15 minutes et un jeton de rafraîchissement de 7 jours. La déconnexion révoque la session côté
serveur.

**Un utilisateur peut-il lire les données d'un autre ?**
Non. Chaque route vérifie que la marque ou le contenu appartient à l'utilisateur connecté, et
répond 404 sinon. Des tests rejouent ces accès croisés pour les fonctions principales.

**Quelles protections contre les abus ?**
Vérification de l'adresse e-mail, limite de tentatives de connexion, 3 inscriptions au plus
par adresse IP sur 24 heures, plafonds d'appels et de dépense.

**Où sont les clés et les secrets ?**
Dans le fichier `.env`, exclu de git. En production, l'API n'est pas exposée directement, la
documentation `/docs` est fermée et un secret JWT fort est exigé au démarrage.

**Et les comptes Facebook et Instagram des utilisateurs ?**
L'application ne voit jamais leur mot de passe : la connexion se fait sur le site de Meta
(OAuth). Les jetons reçus sont chiffrés en base (Fernet) et ne sont jamais envoyés au
navigateur.

**Et les données personnelles ?**
L'utilisateur peut supprimer son compte et toutes ses données. Des pages légales existent.

## 5. Données

**Comment évolue le schéma de la base ?**
Par migrations Alembic : 14 migrations rejouables, et une vérification qui confirme que les
modèles et la base sont alignés.

**Comment sont gérées les versions d'un contenu ?**
Chaque modification ou régénération crée une ligne dans `content_versions`. Le contenu pointe
sur sa version courante ; l'historique reste consultable.

**Toutes les tables servent-elles ?**
Non. 5 tables prévues par la conception existent mais sont vides : `quality_scores`,
`recommendations`, `performance_metrics`, `campaigns` et `visuals`. Elles correspondent aux
modules non réalisés.

## 6. Tests et qualité

**Comment testez-vous une application qui dépend d'une IA ?**
Les tests n'appellent jamais un vrai modèle : un faux fournisseur renvoie des réponses
préparées, ce qui rend les tests rapides, gratuits et répétables. De même, Meta et Instagram
sont simulés par de faux serveurs. Les tests utilisent une vraie base PostgreSQL de test.

**Et la qualité des textes générés ?**
Un script rejoue 20 briefs de référence avec le vrai modèle et mesure le taux de JSON valide
et les dépassements de longueur. Une comparaison Groq / Gemini sur les mêmes demandes est
documentée.

**Quelles sont les limites de vos tests ?**
Pas d'intégration continue : tests et lint sont lancés à la main. Les parcours dans le
navigateur sont vérifiés à la main, sans suite automatisée. Un test a échoué une fois sur
plusieurs passes complètes sans se reproduire ; la cause n'est pas identifiée.

## 7. Publication sur les réseaux

**Comment fonctionne la publication directe ?**
Le propriétaire de l'application déclare une application chez Meta, une seule fois. Chaque
utilisateur clique ensuite sur un bouton, s'identifie chez Meta et autorise la publication.
Pour Facebook, le texte et l'image sont envoyés à la Page. Pour Instagram, l'envoi se fait en
deux temps : Instagram télécharge l'image depuis une adresse publique, puis publie.

**Est-ce que cela marche réellement ?**
Le code suit la documentation de Meta et passe ses tests face à de faux serveurs. La connexion
réelle a été essayée : Meta reconnaît l'application mais refuse pour l'instant les
autorisations, qui restent à configurer côté Meta. Aucune publication réelle n'a encore été
faite.

**Quelles contraintes Meta impose-t-il ?**
Le compte Instagram doit être professionnel. Publier sur Instagram exige un serveur en ligne.
Ouvrir la connexion à n'importe quel compte exige une validation de l'application par Meta.

## 8. Écarts avec la conception et limites

| Sujet | Prévu | Réalisé |
|---|---|---|
| Interface | React | Streamlit |
| Tâches longues | File de tâches | Appel direct, réseaux en parallèle |
| Mots-clés (M4) | NLP local (spaCy, KeyBERT) | Confiés au modèle de langage, puis contrôlés |
| Score de qualité (M5) | Score sur 100 | Non réalisé |
| Recommandations (M6) | Oui | Non réalisé |
| Calendrier (M8) | Avec planning automatique | Dates et statuts ; pas de publication automatique |
| Tableau de bord (M9) | Import CSV, indicateurs | Non réalisé |
| Déploiement | En ligne | Préparé, non mis en ligne |

**Quelle est la principale faiblesse du projet ?**
Le score de qualité et les recommandations, annoncés comme la différence du produit, ne sont
pas réalisés. L'application génère et contrôle, mais ne note pas encore.

**Est-ce que l'application tient la charge ?**
Pas avec les quotas gratuits : environ 3 réseaux par minute pour l'ensemble des utilisateurs.
Un usage réel demande un quota payant. Aucune mesure de charge n'a été faite.

## 9. Suite du projet

1. Score de qualité et recommandations (M5, M6).
2. Publication réelle sur Facebook et Instagram, une fois les autorisations Meta réglées.
3. Publication automatique à l'heure planifiée, avec une file de tâches.
4. Mise en ligne en HTTPS, envoi d'e-mails, sauvegardes hors du serveur.
5. Tableau de bord des performances (M9) et intégration continue.
