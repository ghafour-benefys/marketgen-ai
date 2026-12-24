#* Remerciements

Nous remercions notre encadrant, [NOM DE L'ENCADRANT], pour son suivi, ses remarques et le temps consacré à ce projet tout au long du module « Développement des Applications Intelligentes ».

Nous remercions également l'équipe pédagogique de [NOM DE L'ÉTABLISSEMENT] pour la formation reçue, qui nous a donné les bases nécessaires à la réalisation de ce travail.

Nos remerciements vont enfin à nos familles et à nos camarades, pour leurs encouragements et pour les essais qu'ils ont bien voulu faire de l'application.

#* Résumé

MarketGen AI est une plateforme web qui aide une petite entreprise à produire son contenu marketing. L'utilisateur décrit sa marque, ses audiences et ses produits une seule fois. À partir d'un brief, la plateforme génère trois variantes de texte par réseau social (émotionnelle, informative, promotionnelle), adaptées aux règles de sept plateformes et rédigées en français, en arabe, en darija ou en anglais.

Le projet ne s'arrête pas à la génération. Chaque texte reçoit un score de qualité sur 100, établi selon une grille de six critères : 40 % de la note viennent de règles vérifiables et 60 % du jugement d'un modèle de langage, qui justifie chaque note. Des recommandations en découlent, et une réécriture ciblée applique celles que l'utilisateur choisit. Un contrôle des faits signale ce que le texte affirme sans que cela figure dans la fiche produit.

L'application repose sur une API FastAPI, une base PostgreSQL et une interface Streamlit, le tout lancé par Docker Compose. Tous les appels aux modèles de langage passent par une passerelle unique qui valide les réponses par des schémas Pydantic et bascule d'un fournisseur à l'autre en cas de panne.

Le code est couvert par 280 tests automatisés. Lors d'une évaluation sur 20 briefs réels, toutes les réponses reçues étaient des JSON valides et aucune ne dépassait les longueurs imposées. Dans le scénario de démonstration, l'optimisation a fait passer une variante de 78,75 à 89,25 sur 100. Le tableau de bord des performances et la publication automatique restent à réaliser.

**Mots-clés :** intelligence artificielle générative, modèle de langage, marketing digital, génération de contenu, score de qualité, FastAPI, Streamlit, PostgreSQL.

#* Abstract

MarketGen AI is a web platform that helps a small business produce its marketing content. The user describes the brand, its audiences and its products once. From a brief, the platform generates three text variants per social network (emotional, informative, promotional), adapted to the rules of seven platforms and written in French, Arabic, Moroccan Darija or English.

The project goes beyond generation. Each text receives a quality score out of 100, based on a six-criterion rubric: 40% of the score comes from verifiable rules and 60% from the judgment of a language model, which justifies each grade. Recommendations follow from the score, and a targeted rewrite applies the ones the user selects. A fact check flags statements that do not appear in the product sheet.

The application is built on a FastAPI backend, a PostgreSQL database and a Streamlit interface, all started with Docker Compose. Every call to a language model goes through a single gateway that validates responses against Pydantic schemas and falls back from one provider to the next when a provider fails.

The code is covered by 280 automated tests. In an evaluation on 20 real briefs, every response received was valid JSON and none exceeded the length limits. In the demonstration scenario, optimization raised one variant from 78.75 to 89.25 out of 100. The performance dashboard and automatic publishing remain future work.

**Keywords:** generative artificial intelligence, large language model, digital marketing, content generation, quality score, FastAPI, Streamlit, PostgreSQL.

#toc

#lof

#lot

#* Liste des abréviations

Table: -

| Abréviation | Signification |
|---|---|
| API | Application Programming Interface, interface de programmation |
| CGU | Conditions générales d'utilisation |
| CRUD | Create, Read, Update, Delete : créer, lire, modifier, supprimer |
| CTA | Call To Action, appel à l'action |
| CTR | Click-Through Rate, taux de clics |
| HTTP | HyperText Transfer Protocol |
| IA | Intelligence artificielle |
| JSON | JavaScript Object Notation |
| JWT | JSON Web Token, jeton d'authentification signé |
| KPI | Key Performance Indicator, indicateur de performance |
| LLM | Large Language Model, grand modèle de langage |
| NLP | Natural Language Processing, traitement automatique du langage |
| OAuth | Protocole de délégation d'autorisation |
| ORM | Object-Relational Mapping, correspondance objet-relationnel |
| REST | Representational State Transfer |
| SaaS | Software as a Service, logiciel en tant que service |
| SMTP | Simple Mail Transfer Protocol |
| SQL | Structured Query Language |
| UML | Unified Modeling Language |
| UUID | Universally Unique Identifier, identifiant unique |

#* Introduction générale

## Contexte

Les réseaux sociaux sont devenus le premier canal de communication des petites entreprises. Y être présent suppose de publier régulièrement, et chaque plateforme a ses usages : une légende Instagram ne ressemble ni à une publication LinkedIn ni à un e-mail promotionnel. Au Maroc s'ajoute la question de la langue, puisqu'une même marque s'adresse à ses clients en français, en arabe et en darija.

Les modèles de langage ont rendu la rédaction automatique accessible, et de nombreux outils génèrent un texte marketing à partir de quelques mots. Mais produire un texte ne suffit pas : il faut encore savoir s'il est clair, fidèle à la marque, adapté à la plateforme et exact. Les études récentes montrent que les professionnels y gagnent en vitesse, mais butent sur le contrôle de la qualité et sur le respect de la voix de marque.

## Problématique

Ce projet part de la question suivante : comment une petite entreprise, sans rédacteur, peut-elle produire un contenu marketing adapté à chaque plateforme et à sa langue, tout en gardant la maîtrise de sa qualité et de son exactitude ?

Cette question en contient trois : comment obtenir d'un modèle un texte qui respecte la marque et la plateforme, comment évaluer ce texte de façon compréhensible, et comment aider l'utilisateur à l'améliorer sans décider à sa place.

## Objectifs

Le projet MarketGen AI poursuit quatre objectifs :

- construire une application web complète, de la base de données à l'interface, qui génère du contenu marketing en trois variantes pour sept plateformes et quatre langues ;
- concevoir une couche d'intelligence artificielle fiable, où chaque réponse du modèle est validée avant d'être montrée ;
- proposer un score de qualité transparent, accompagné de recommandations et d'une réécriture ciblée ;
- livrer un logiciel testé, documenté et installable en une commande.

## Démarche et plan du rapport

Le rapport décrit uniquement ce qui fonctionne réellement. Le code a d'abord été audité module par module, et tous les chiffres cités proviennent d'exécutions lancées le 24 décembre 2026. Ce qui était prévu et n'a pas été terminé figure dans la partie « Limites et perspectives ».

Le rapport compte sept chapitres : le contexte et les outils existants, l'analyse des besoins, la conception, la composante d'intelligence artificielle, la réalisation, les tests et l'évaluation, puis la gestion du projet. Il se termine par les limites, les perspectives et une conclusion générale.
