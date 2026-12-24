# Chapitre 7 — Gestion de projet

Ce chapitre décrit le déroulement du projet : ses phases, la répartition du travail, les outils de collaboration et les difficultés rencontrées.

## 7.1 Phases du projet

Le projet s'est déroulé en cinq phases (tableau 7.1). Les dates sont celles de l'historique Git, qui commence le 11 décembre 2026 ; à cette date, le socle de l'application existait déjà.

Table: Tableau 7.1 — Phases du projet

| Phase | Période | Travaux réalisés |
|---|---|---|
| 1. Cadrage et socle | Avant le 11 décembre | Cahier des charges, architecture, comptes, marques, première version de la génération |
| 2. Couche IA et sécurité | 11 et 12 décembre | Fournisseurs gratuits et chaîne de secours, darija, contrôle des faits, quotas, vérification d'e-mail, mot de passe oublié, pages légales |
| 3. Fonctions de gestion | 16 et 17 décembre | Visuels, mots-clés, calendrier, export, liaison avec Facebook et Instagram, documents intermédiaires |
| 4. Analyse et optimisation | 20 et 21 décembre | Score de qualité, recommandations, réécriture ciblée, relais pour la publication |
| 5. Finalisation | 24 décembre | Audit du code, nettoyage du dépôt, script de démonstration, évaluation, diagrammes, rapport |

Le travail a suivi une démarche itérative. Chaque fonction a été livrée entière, avec ses tests, avant de passer à la suivante. L'ordre initial a été modifié une fois : les fonctions de gestion ont été réalisées avant le score de qualité, dont la grille demandait davantage de réflexion.

L'historique compte une cinquantaine de commits, chacun sur un seul sujet, avec un message en français.

## 7.2 Répartition des tâches

L'équipe compte quatre membres. Le tableau 7.2 indique le domaine dont chacun a eu la charge.

Table: Tableau 7.2 — Répartition des tâches

| Membre | Domaine principal | Tâches |
|---|---|---|
| Abdelghafour Mikali | Architecture et couche IA | Architecture, API FastAPI, passerelle IA et chaîne de fournisseurs, sécurité des comptes, intégration |
| Mohamed Aouijil | Analyse du contenu | Score de qualité, recommandations, optimisation, relais de publication |
| Diaa Abou Amer Eddine | Interface et gestion | Interface Streamlit, calendrier éditorial, export |
| Ayman Elgarnaoui | Qualité et documentation | Tests, évaluation, visuels, documentation |

L'intégration des contributions dans la branche principale a été centralisée, afin de garder un historique linéaire et une suite de tests toujours verte.

## 7.3 Outils de collaboration

Le tableau 7.3 présente les outils qui ont servi au travail en commun.

Table: Tableau 7.3 — Outils de collaboration

| Besoin | Outil | Usage |
|---|---|---|
| Gestion de version | Git et GitHub | Dépôt commun, historique, fusion des contributions |
| Environnement commun | Docker Compose | Même environnement sur chaque poste, sans installation locale |
| Qualité | pytest et ruff | Tests automatisés et analyse statique du code |
| Schéma de la base | Alembic | Une migration par évolution, appliquée au démarrage |
| Documentation | Markdown et PlantUML | README, guide technique, diagrammes versionnés avec le code |

Docker a évité les écarts entre les postes, et les migrations Alembic ont joué le même rôle pour la base : après la récupération du travail d'un autre membre, le schéma se met à jour seul au démarrage.

## 7.4 Difficultés rencontrées et solutions

Le tableau 7.4 résume les difficultés et la solution apportée à chacune.

Table: Tableau 7.4 — Difficultés rencontrées et solutions apportées

| Difficulté | Solution apportée |
|---|---|
| Les offres gratuites des fournisseurs de modèles saturent vite | Chaîne de secours entre trois fournisseurs, attente sur les limites « par minute », message clair en dernier recours |
| Le modèle renvoie parfois un JSON incomplet | Validation par schéma et réparation unique |
| En darija, des mots mêlent deux alphabets | Détection par le serveur et régénération de la variante |
| Le modèle invente des faits sur les produits | Règle dans les prompts et contrôle après génération, avec encadré d'avertissement |
| Les générateurs d'images déforment le texte, surtout en arabe | Texte dessiné par le serveur sur un fond |
| Streamlit perd la session au rechargement de la page | Session conservée côté navigateur et renouvelée par l'API |
| Meta exige une application validée et une adresse publique pour les images | Relais local et diagnostic de configuration ; publication non aboutie |
| Le script d'évaluation ne suivait plus l'évolution des gabarits | Correction du jeu de données et ajout de tests |

La difficulté la plus coûteuse a été la liaison avec Meta. Le code de publication est écrit et testé avec des réponses simulées, mais Meta n'accorde les autorisations nécessaires qu'à une application validée, et Instagram exige que l'image soit accessible à une adresse publique. La leçon retenue est de vérifier les conditions d'accès d'un service externe avant d'engager le développement.
