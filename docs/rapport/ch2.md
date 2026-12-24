# Chapitre 2 — Analyse et spécification des besoins

Ce chapitre décrit les utilisateurs de la plateforme, ce qu'elle doit faire et les contraintes qu'elle doit respecter. Pour chaque besoin, il indique l'état réel de la réalisation, établi par l'audit du code.

## 2.1 Acteurs

Le système a un acteur principal et trois acteurs secondaires.

Le **responsable marketing** est l'utilisateur de la plateforme. Il peut s'agir du gérant d'une petite entreprise, d'un indépendant ou d'un chargé de communication. Il crée un compte, décrit sa marque, rédige des briefs, lit les textes proposés, les corrige et décide de ce qui sera publié.

Le **modèle de langage** est un service externe. Il reçoit un prompt et renvoie un texte structuré. Il intervient dans cinq cas d'utilisation : le Brand Brief, la génération, les mots-clés, l'évaluation et l'optimisation.

Le **service d'envoi d'e-mails** transmet les codes de vérification et de réinitialisation du mot de passe. Les **réseaux sociaux** (Facebook et Instagram, par l'intermédiaire de Meta) sont la destination prévue des publications ; cette liaison n'a pas abouti en conditions réelles et n'est donc pas comptée parmi les fonctions réalisées.

## 2.2 Besoins fonctionnels

Le cahier des charges découpe le produit en dix modules, notés M1 à M10. Le tableau 2.1 rappelle le besoin de chacun et son état à la fin du projet.

Table: Tableau 2.1 — Besoins fonctionnels par module et état de réalisation

| Module | Besoin | État |
|---|---|---|
| M1 Profil d'entreprise | Décrire la marque, ses audiences et ses produits ; obtenir une synthèse de son style | Fait |
| M2 Génération | Produire trois variantes de texte à partir d'un brief | Fait |
| M3 Adaptation aux plateformes | Respecter les règles de chaque plateforme | Fait, étendu à 7 plateformes |
| M4 Mots-clés et hashtags | Proposer des mots-clés et des hashtags classés | Fait autrement : par le modèle de langage, sans NLP local |
| M5 Content Quality Score | Noter chaque texte sur 100 selon six critères | Fait |
| M6 Recommandations | Conseiller et réécrire le texte de façon ciblée | Fait |
| M7 Visuels | Produire une image pour le post | Fait autrement : texte dessiné par le serveur |
| M8 Calendrier | Planifier les publications et suivre leur statut | Partiel : pas de publication automatique |
| M9 Tableau de bord | Importer et suivre les performances | Non fait |
| M10 Historique | Conserver les versions, rechercher, exporter | Partiel : ni comparaison côte à côte ni campagnes |

Trois besoins transverses complètent ces modules. Le premier est la **gestion des comptes** : inscription, vérification de l'adresse e-mail, connexion, mot de passe oublié, suppression du compte. Le deuxième est la **maîtrise de la dépense** : un nombre d'appels au modèle limité par utilisateur et un plafond global par jour. Le troisième est le **contrôle des faits** : signaler tout ingrédient, prix, certification ou promesse que le texte avance sans que la fiche produit le contienne.

## 2.3 Besoins non fonctionnels

Le tableau 2.2 liste les besoins non fonctionnels et la réponse apportée à chacun.

Table: Tableau 2.2 — Besoins non fonctionnels et réponse apportée

| Besoin | Exigence | Réponse apportée |
|---|---|---|
| Sécurité | Protéger les comptes et les clés | Mots de passe hachés (Argon2), jetons JWT de 15 minutes, session révocable, clés lues par l'API seule |
| Cloisonnement | Un utilisateur ne voit que ses données | Chaque route vérifie le propriétaire de la marque ; sinon, réponse 404 |
| Fiabilité de l'IA | Ne jamais afficher une réponse inexploitable | Validation par schéma, une réparation au plus, message d'erreur clair |
| Disponibilité de l'IA | Résister à la panne d'un fournisseur | Chaîne de secours entre trois fournisseurs |
| Performance | Répondre dans un délai acceptable | Un essai borné à 40 secondes, une génération à 120 secondes |
| Ergonomie | Être utilisable sans formation | Assistant de création de marque, parcours en étapes, messages en français |
| Multilinguisme | Écrire en français, arabe, darija et anglais | Consigne de langue dans le prompt, affichage de droite à gauche, détection des mots mêlant deux alphabets |
| Portabilité | S'installer simplement | Trois services lancés par une commande Docker Compose |
| Maintenabilité | Faire évoluer le code sans régression | 280 tests automatisés, analyse statique, migrations versionnées |

L'interface elle-même est en français. Le multilinguisme concerne les contenus générés, pas les menus.

## 2.4 Diagramme de cas d'utilisation

La figure 2.1 présente les cas d'utilisation réalisés. Le responsable marketing déclenche chacun d'eux ; cinq font appel au modèle de langage.

![Figure 2.1 — Diagramme de cas d'utilisation de MarketGen AI](cas-utilisation.png){h=13.5}

Le parcours nominal suit l'ordre du diagramme. L'utilisateur crée son compte, décrit sa marque et demande le Brand Brief. Il rédige ensuite un brief et obtient trois variantes par plateforme. Pour chaque variante, il peut demander des mots-clés, consulter le score, appliquer des recommandations, créer le visuel, planifier la publication et exporter le résultat.

## 2.5 User stories principales

Les besoins ont été formulés du point de vue de l'utilisateur. Le tableau 2.3 reprend les récits principaux et leur critère d'acceptation.

Table: Tableau 2.3 — User stories principales

| N° | En tant que responsable marketing, je veux… | Critère d'acceptation |
|---|---|---|
| 1 | décrire ma marque une seule fois | Le profil est repris dans tous les briefs sans nouvelle saisie |
| 2 | obtenir une synthèse du style de ma marque | Le Brand Brief donne le style, le ton, le vocabulaire et trois stratégies |
| 3 | générer un post pour plusieurs réseaux à la fois | Chaque réseau choisi reçoit trois variantes distinctes |
| 4 | écrire en darija | Le texte est en alphabet arabe et s'affiche de droite à gauche |
| 5 | savoir si un texte est bon | Une note sur 100 est affichée avec le détail par critère |
| 6 | comprendre pourquoi une note est basse | Chaque critère affiche une justification |
| 7 | améliorer un point précis sans tout réécrire | L'optimisation ne modifie que les critères cochés |
| 8 | être prévenu d'une information inventée | Les faits absents de la fiche produit sont signalés |
| 9 | retrouver un ancien texte | La bibliothèque propose une recherche et l'historique des versions |
| 10 | préparer mon planning | Une date et un statut sont attachés à chaque contenu |
| 11 | transmettre mes textes | L'export produit un fichier PDF ou texte |

Ces onze récits sont réalisés. Deux récits du cahier des charges ne le sont pas : « suivre les performances de mes publications » (M9) et « publier automatiquement à l'heure prévue » (M8).
