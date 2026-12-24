# Chapitre 6 — Tests et évaluation

Ce chapitre rend compte de la vérification du projet. Tous les chiffres proviennent d'exécutions lancées le 24 décembre 2026 sur la version finale du code. Aucun n'est estimé.

## 6.1 Tests automatisés

La suite compte 280 tests, répartis dans 26 fichiers. Elle s'exécute en environ cinq minutes et les 280 tests réussissent (tableau 6.1).

Table: Tableau 6.1 — Répartition des tests par domaine

| Domaine | Tests | Ce qui est vérifié |
|---|---|---|
| Passerelle IA et fournisseurs | 49 | Validation, réparation unique, chaîne de secours, délais, journal des appels |
| Publication sur les réseaux | 47 | Liaison des comptes, signature des images, cas d'erreur (réponses simulées) |
| Comptes et sécurité | 43 | Inscription, vérification, limites de tentatives, révocation, suppression |
| Génération | 30 | Variantes, longueurs, raccourcissement, versions, cloisonnement |
| Marques et Brand Brief | 29 | Marques, audiences, produits, contrôle des faits |
| Score de qualité | 26 | Règles par critère, combinaison avec le jugement du modèle |
| Recommandations et optimisation | 18 | Seuils, priorités, réécriture ciblée, conflits de version |
| Visuels | 18 | Formats par réseau, texte latin et arabe, fond de secours |
| Mots-clés, calendrier, export | 14 | Plafonds de hashtags, statuts, fichiers PDF et texte |
| Configuration et scripts | 6 | Réglages, script d'e-mail, jeu d'essai de l'évaluation |
| **Total** | **280** | |

Trois choix structurent ces tests. Ils s'exécutent contre une vraie base PostgreSQL, distincte de la base de travail, car le projet utilise des types propres à PostgreSQL. Aucun test n'appelle un vrai modèle : un double de test renvoie des réponses préparées, y compris invalides. Enfin, la plupart sont des tests d'intégration, qui appellent une route de l'API et vérifient la réponse et l'état de la base.

Le cloisonnement entre utilisateurs fait l'objet de tests dédiés : un utilisateur qui demande la ressource d'un autre reçoit une réponse 404.

L'analyse statique du code par l'outil ruff ne signale aucune erreur. La couverture de code n'a pas été mesurée.

Les tests ont joué leur rôle pendant la finalisation. Le script d'évaluation, qui n'était couvert par aucun test, ne fonctionnait plus depuis l'ajout des ingrédients aux fiches produit : son jeu de données n'avait pas suivi l'évolution du gabarit. Il a été corrigé et deux tests le couvrent désormais.

## 6.2 Évaluation de la génération

Les tests automatisés vérifient le code, pas la qualité des réponses d'un vrai modèle. Un script, `eval_briefs.py`, complète la vérification : il rejoue vingt briefs avec les vrais fournisseurs, par le même code que l'API. Les briefs portent sur la marque de démonstration et varient les paramètres : quatre objectifs, cinq plateformes, quatre langues et huit types de contenu.

Le script a été lancé deux fois (tableau 6.2).

Table: Tableau 6.2 — Résultats de l'évaluation sur vingt briefs réels

| Mesure | Passe 1 | Passe 2 |
|---|---|---|
| Briefs traités en parallèle | 2 | 1 |
| Briefs aboutis | 17 sur 20 | 20 sur 20 |
| Variantes produites | 51 sur 60 | 60 sur 60 |
| JSON valides au premier essai, parmi les réponses reçues | 17 sur 17 | 20 sur 20 |
| Réparations nécessaires | 0 | 0 |
| Dépassements de longueur | 0 | 0 |
| Durée médiane d'un brief | 4,0 s | 5,6 s |
| Durée moyenne d'un brief | 8,6 s | 5,4 s |
| Brief le plus lent | 45,3 s | 12,8 s |
| Appels au modèle | 19 | 24 |

Deux résultats sont nets. Toutes les réponses reçues, soit 37 sur 37, étaient des JSON valides dès le premier essai : le mécanisme de réparation n'a jamais eu à intervenir. Et aucune des 111 variantes produites ne dépassait la longueur imposée par sa plateforme.

Les trois échecs de la première passe ont une cause extérieure au code. Les fournisseurs gratuits étaient saturés au même moment : Groq a répondu qu'il avait atteint sa limite de débit, et les deux modèles Gemini ont répondu qu'ils étaient surchargés. La chaîne de secours a épuisé ses possibilités, et l'utilisateur aurait reçu le message « Gemini est momentanément indisponible. Réessayez dans un instant. » En traitant un brief à la fois, la seconde passe n'a connu aucun échec.

La darija a déclenché le contrôle des alphabets mêlés quatre fois sur les deux passes, par exemple pour le mot « الحammam ». Les variantes concernées ont été régénérées automatiquement.

Cette évaluation a une portée limitée. Elle mesure la forme des réponses : validité, longueur, délai. Elle ne dit rien de la qualité rédactionnelle des textes, en particulier en darija, qui n'a pas été jugée par des locuteurs.

## 6.3 Temps de réponse

Le journal des appels enregistre la durée de chaque appel au modèle. Le tableau 6.3 donne les durées relevées pendant le scénario de démonstration.

Table: Tableau 6.3 — Durée des appels au modèle dans le scénario de démonstration

| Tâche | Appels | Durée moyenne | Durée maximale |
|---|---|---|---|
| Brand Brief | 1 | 1,3 s | 1,3 s |
| Génération (3 variantes) | 3 | 1,8 s | 2,0 s |
| Analyse (jugement du modèle) | 4 | 4,4 s | 10,4 s |
| Mots-clés | 1 | 0,9 s | 0,9 s |
| Optimisation | 1 | 1,5 s | 1,5 s |

Du point de vue de l'utilisateur, la génération de trois variantes pour un réseau, score compris, a pris 5,0 secondes entre le clic et l'affichage. L'optimisation a pris 3,8 secondes, nouvelle évaluation comprise.

Ces durées dépendent de la charge des fournisseurs. Sur les 64 appels de génération de tout l'historique de développement, la durée médiane est de 7,5 secondes et la plus longue de 77 secondes.

## 6.4 Scores obtenus

Le tableau 6.4 donne les scores des neuf variantes générées pendant la démonstration, toutes évaluées par la méthode hybride.

Table: Tableau 6.4 — Scores des variantes du scénario de démonstration

| Brief | Plateforme | Émotionnelle | Informative | Promotionnelle |
|---|---|---|---|---|
| Lancement du sérum | Instagram | 91,75 | 78,75 | 83,25 |
| Lancement du sérum | Facebook | 94,00 | 89,75 | 93,75 |
| Conseil beauté du matin | Instagram | 83,00 | 87,50 | 87,50 |

Les scores vont de 78,75 à 94, avec une moyenne de 87,7. Ils distinguent bien les variantes entre elles, ce qui est leur premier usage : aider à choisir. Ils se concentrent en revanche dans le haut de l'échelle : la grille discrimine surtout par l'appel à l'action et par l'adaptation à la plateforme.

Une seule optimisation a été réalisée dans le scénario. Elle a fait passer la variante informative pour Instagram de 78,75 à 89,25, soit un gain de 10,5 points, dont 6,75 sur le critère visé (tableau 4.4). Un seul cas ne permet pas de conclure sur l'efficacité générale de l'optimisation.

## 6.5 Vérification de l'installation

L'installation a été vérifiée à partir d'un clone neuf du dépôt, avec le fichier de configuration d'exemple. Les trois services ont démarré, les quatorze migrations se sont appliquées seules, et le script de démonstration a créé le compte et la marque. La connexion a ensuite été vérifiée dans un navigateur. L'historique complet du dépôt a aussi été parcouru à la recherche de clés ou de mots de passe : aucun secret n'y figure.
