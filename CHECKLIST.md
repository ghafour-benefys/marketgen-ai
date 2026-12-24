# Vérification de cohérence des livrables

Contrôle fait le 24 décembre 2026. Les livrables comparés sont le dépôt (README, `AUDIT.md`),
le rapport `docs/rapport_final.pdf` et la présentation de soutenance préparée par l'équipe
(20 diapositives, fichier `MarketGen-AI-Plan-professeur.pptx`, hors dépôt à cette date).

Légende : ✅ cohérent · ⚠️ écart à corriger par l'équipe · ❌ manquant.

## 1. Identité

| Point | Dépôt | Rapport | Présentation | État |
|---|---|---|---|---|
| Nom du projet | MarketGen AI | MarketGen AI | MarketGen AI | ✅ |
| Membres | 4 noms (README, LICENSE) | 4 noms (page de garde, tableau 7.2) | 4 noms | ⚠️ voir ci-dessous |
| Établissement | non mentionné | `[NOM DE L'ÉTABLISSEMENT]` | non mentionné | ❌ à renseigner |
| Encadrant | non mentionné | `[NOM DE L'ENCADRANT]` | non mentionné | ❌ à renseigner |
| Année universitaire | — | 2025–2026 (valeur de la consigne) | — | ⚠️ les dates du projet sont en décembre 2026 : vérifier s'il faut 2026–2027 |
| Module | — | Développement des Applications Intelligentes | — | ✅ |

**Orthographe d'un nom.** Le dépôt et le rapport écrivent « Diaa Abou Amer Eddine ». La
présentation écrit « Diae-edin ABUAMOUR ». Une seule des deux formes doit rester : corriger
soit `README.md`, `LICENSE` et `docs/rapport/build_rapport.py` (liste `MEMBERS`), soit les
diapositives 1 et 20.

## 2. Modules présentés comme réalisés

Référence : section 2 de `AUDIT.md`.

| Module | AUDIT | README | Rapport | Présentation | État |
|---|---|---|---|---|---|
| M1 Profil, Brand Brief | Fait | Fait | Fait | présenté | ✅ |
| M2 Génération, 3 variantes | Fait | Fait | Fait | présenté | ✅ |
| M3 7 plateformes | Fait, étendu | Fait | Fait | 7 canaux | ✅ |
| M4 Mots-clés | Fait autrement | par le modèle | par le modèle, sans NLP local | non détaillé | ✅ |
| M5 Score sur 100 | Fait | Fait | Fait | grille et 40 % / 60 % | ✅ |
| M6 Recommandations, optimisation | Fait | Fait | Fait | présenté | ✅ |
| M7 Visuels | Fait autrement | texte dessiné | texte dessiné | non détaillé | ✅ |
| M8 Calendrier | Partiel | sans publication automatique | sans publication automatique | « aucun envoi automatique » | ✅ |
| M9 Tableau de bord | Non fait | limites | limites | perspective | ✅ |
| M10 Historique | Partiel | limites | limites | versions | ✅ |
| Publication Facebook / Instagram | Partiel, jamais aboutie | limites | limites | « essais simulés, publication réelle à valider » | ✅ |

## 3. Chiffres

| Chiffre | AUDIT | README | Rapport | Présentation | État |
|---|---|---|---|---|---|
| Tests automatisés | 280 | 280 | 280 | **278** (diapositive 16) | ⚠️ mettre 280 |
| Routes de l'API | 54 | 54 | 54 | — | ✅ |
| Tables | 20 | 20 | 20 | — | ✅ |
| Migrations | 14 | 14 | 14 | — | ✅ |
| Pages de l'interface | 9 | 9 | 9 | — | ✅ |
| Plateformes, langues, variantes | 7, 4, 3 | 7, 4, 3 | 7, 4, 3 | 7, 4, 3 | ✅ |
| Grille du score | 20, 20, 15, 15, 15, 15 | idem | idem | idem | ✅ |
| Pondération règles / modèle | 40 % / 60 % | idem | idem | idem | ✅ |
| Évaluation sur 20 briefs | 17 sur 20, puis 20 sur 20 | idem | idem | absente | ✅ |
| Optimisation mesurée | 78,75 → 89,25 | idem | idem | autre exemple (voir section 4) | ✅ |

## 4. Exemples et scénario

| Point | Dépôt et rapport | Présentation | État |
|---|---|---|---|
| Marque de démonstration | « Éclat Atlas », cosmétiques, créée par `seed_demo` | « Dar Zitoun », huile d'olive | ⚠️ deux marques différentes : l'annoncer à l'oral, ou refaire la démonstration avec Éclat Atlas |
| Exemple d'optimisation | appel à l'action 8,25 → 15 sur 15, score hybride | appel à l'action 7,5 → 15 sur 15, règles seules | ✅ deux exemples réels, de marques différentes |
| Comparaison des modèles du 12 décembre | `docs/comparaison-modeles.md` | diapositive 17 | ✅ non reprise dans le rapport |

## 5. Diagrammes et captures

| Point | État |
|---|---|
| Diagrammes du README et du rapport : mêmes fichiers `docs/images/*.png`, sources PlantUML dans `docs/images/sources/` | ✅ |
| Captures du README et du rapport : mêmes fichiers `docs/images/screens/` (3 captures recadrées dans le rapport pour la lisibilité) | ✅ |
| Diagrammes de la présentation : redessinés dans PowerPoint, mêmes éléments (architecture en trois services, cas d'utilisation, séquence) ; elle ajoute des diagrammes de classes, d'activité et de déploiement absents du rapport | ⚠️ pas les mêmes images que le rapport |

## 6. Dépôt

| Point | État |
|---|---|
| `.gitignore`, licence MIT, aucun secret dans l'historique | ✅ |
| `ruff check` sans erreur, 280 tests réussis | ✅ |
| `docker compose up` vérifié depuis un clone neuf | ✅ |
| `seed_demo.py` | ✅ |
| `docs/rapport_final.pdf` | ✅ |
| `docs/presentation.pptx` | ❌ à déposer par l'équipe |
| Lien du dépôt dans le rapport (annexe A) : `https://github.com/ghafour-benefys/marketgen-ai` | ✅ |
| Dépôt public, étiquette `v1.0.0`, version « Version finale » | ✅ |

## 7. Format du rapport

| Exigence | Constat | État |
|---|---|---|
| 35 à 50 pages hors annexes | 42 pages de l'introduction à la conclusion ; 63 pages au total avec pages liminaires (9), bibliographie (2) et annexes (10) | ✅ |
| Times New Roman 12, interligne 1,15, marges 2,5 cm | réglés dans `docs/rapport/build_rapport.py` | ✅ |
| Titres numérotés, pagination, en-tête au nom du projet | présents | ✅ |
| Figures et tableaux numérotés, légendés, cités | 21 figures et 20 tableaux, tous cités dans le texte | ✅ |
| Relecture page par page du PDF | faite : aucun titre orphelin, aucune figure coupée, aucun texte provisoire hors les deux mentions entre crochets | ✅ |

## 8. À faire par l'équipe

1. Renseigner l'établissement et l'encadrant sur la page de garde et dans les remerciements
   (`docs/rapport_final.docx`, puis « Enregistrer sous » PDF).
2. Vérifier l'année universitaire.
3. Trancher l'orthographe du nom signalée en section 1.
4. Valider ou corriger la répartition des tâches (README et tableau 7.2 du rapport) : elle a
   été proposée à partir du contenu du dépôt.
5. Dans la présentation : passer de 278 à 280 tests, puis déposer le fichier dans
   `docs/presentation.pptx`. La consigne demande 14 à 16 diapositives ; la présentation en
   compte 20.
6. Régénérer les clés d'API et le secret Meta qui ont circulé dans une conversation.
