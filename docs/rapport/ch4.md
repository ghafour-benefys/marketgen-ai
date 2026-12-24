# Chapitre 4 — Composante intelligence artificielle

Ce chapitre décrit ce que fait l'intelligence artificielle dans MarketGen AI : la génération des textes, les mots-clés, le score de qualité, puis les recommandations et l'optimisation. Tous les exemples sont de vraies entrées et de vraies sorties, relevées le 24 décembre 2026 dans le scénario de démonstration.

## 4.1 Génération par modèle de langage

### 4.1.1 Stratégie de prompting

Le prompt de génération est construit en couches. Chaque couche apporte un type d'information, et l'ensemble est assemblé par le gabarit `generate_post.v1.j2`.

- **Le rôle et les règles communes.** Le modèle est un rédacteur marketing. Il doit répondre en JSON, dans la langue demandée, et ne citer que des faits fournis.
- **La marque.** Nom, secteur, description, ton, mots à utiliser et mots à éviter.
- **Le Brand Brief.** La synthèse rédigée une fois par l'IA : style, consignes de ton, vocabulaire, stratégies de contenu.
- **Le produit et l'audience**, s'ils sont choisis : bénéfices, ingrédients, points de vente, prix, centres d'intérêt.
- **Le brief.** Objectif, type de contenu, sujet, ton, consignes supplémentaires.
- **Les règles de la plateforme.** Longueurs, nombre de hashtags et d'emojis, structure attendue.

Cette construction évite de demander à l'utilisateur d'écrire un prompt. Il remplit un formulaire court ; le système se charge de fournir au modèle tout le contexte utile.

Le Brand Brief joue un rôle particulier. Il est produit une seule fois, à partir du profil saisi, puis réinjecté dans chaque génération. Pour la marque de démonstration, le modèle a rédigé la synthèse suivante : « Éclat Atlas incarne une élégance chaleureuse et authentique, mêlant le savoir-faire marocain à une approche moderne du soin. » Il a ajouté trois consignes de ton, dix mots à utiliser, trois mots à éviter et trois stratégies de contenu, dont « Rituels et traditions » et « Vie active et gain de temps ».

### 4.1.2 Trois variantes par plateforme

Un seul appel au modèle produit trois variantes, qui diffèrent par leur angle.

- La variante **émotionnelle** raconte une expérience et cherche l'identification.
- La variante **informative** explique le produit et donne des faits.
- La variante **promotionnelle** met en avant l'offre et pousse à l'action.

Demander les trois dans le même appel présente deux avantages. Le modèle voit les trois angles ensemble et les différencie mieux. Et un seul appel suffit là où il en faudrait trois.

Chaque variante est un objet structuré : une accroche, un texte principal, un appel à l'action et des hashtags. Certains types de contenu ajoutent des champs : l'objet et l'aperçu pour un e-mail, les scènes pour un script vidéo, le titre et les mots-clés pour une épingle Pinterest.

### 4.1.3 Adaptation par plateforme

Les règles des sept plateformes sont décrites dans un fichier de configuration, `platform_rules.yaml`. Le tableau 4.1 en donne les valeurs principales.

Table: Tableau 4.1 — Règles appliquées par plateforme

| Plateforme | Accroche (max.) | Texte visé | Texte (max.) | Emojis | Hashtags |
|---|---|---|---|---|---|
| Instagram | 125 | 600 | 2 200 | 2 à 6 | 15 à 20 |
| Facebook | 120 | 400 | 1 500 | 0 à 3 | 1 à 3 |
| LinkedIn | 140 | 1 000 | 3 000 | 0 à 2 | 3 à 5 |
| TikTok | 90 | 150 | 2 200 | 1 à 4 | 3 à 5 |
| Pinterest | 100 | 300 | 500 | 0 à 2 | aucun |
| X | 100 | 120 | 200 | 0 à 2 | 1 à 2 |
| E-mail | 120 | 900 | 2 500 | 0 à 2 | aucun |

Les longueurs sont exprimées en caractères. TikTok demande en plus un script de 3 à 6 scènes, Pinterest un titre et 5 à 10 mots-clés, l'e-mail un objet de 60 caractères au plus.

Ces règles servent deux fois. Elles sont d'abord insérées dans le prompt, pour que le modèle écrive dans le bon format. Elles sont ensuite vérifiées par le serveur sur la réponse. Si un texte dépasse sa limite, un second appel demande au modèle de le raccourcir, une seule fois. Si le dépassement subsiste, le texte est conservé et signalé, jamais tronqué.

### 4.1.4 Langues et darija

La langue est une consigne du prompt. Pour la darija, la consigne précise : « darija marocaine, écrite en alphabet arabe, telle qu'on la parle au quotidien ». L'interface affiche alors le texte de droite à gauche.

Les premiers essais ont révélé un défaut propre à la darija : le modèle produit parfois des mots qui mêlent lettres arabes et lettres latines. Lors de l'évaluation du 24 décembre, il a par exemple écrit « الحammam ». Le serveur détecte ces mots, demande une nouvelle génération de la variante concernée, et signale le problème s'il persiste.

### 4.1.5 Contrôle des faits

Un modèle de langage peut inventer. Deux protections ont été mises en place.

La première est dans le prompt : seuls les faits de la fiche produit et du profil de marque sont autorisés. La seconde intervient après la génération. Le serveur relit chaque texte et compare ce qu'il affirme aux données saisies, dans plusieurs catégories : ingrédients, lieux de vente, certifications, promotions et garanties, promesses de santé, devises et chiffres. Tout élément absent de la fiche est affiché dans un encadré « À vérifier avant publication ».

Ce contrôle repose sur un lexique, pas sur une compréhension du texte. Il signale, il ne bloque pas : la décision reste à l'utilisateur.

### 4.1.6 Exemple réel

Le brief suivant a été saisi dans le Studio avec la marque de démonstration.

```json
{
  "objective": "conversion",
  "content_type": "post_social",
  "platforms": ["instagram", "facebook"],
  "language": "fr",
  "tone": "amical",
  "topic": "Lancement du Sérum Éclat à l'huile d'argan",
  "product": "Huile de figue de barbarie"
}
```

Parmi les six variantes obtenues, voici la variante informative pour Instagram, telle que le modèle l'a renvoyée (hashtags abrégés).

```json
{
  "variant_type": "informative",
  "hook": "Tout savoir sur le nouveau Sérum Éclat à l'huile d'argan en 3 points clés !",
  "body": "Le Sérum Éclat à l'huile d'argan, fraîchement lancé, est formulé à partir d'huile d'argan pure, pressée à froid. Cette technique préserve la vitamine E et les acides gras essentiels, garantissant une hydratation profonde du contour des yeux. [...]",
  "cta": "Essaye-le maintenant",
  "hashtags": ["naturel", "éclat", "rituel", "argan", "figuedebarbarie", "..."]
}
```

La réponse était un JSON valide dès le premier essai. Le texte principal compte 681 caractères, pour une limite de 2 200, et la variante porte 20 hashtags, dans la fourchette demandée pour Instagram.

Cet exemple montre aussi une limite. Le produit sélectionné dans le formulaire était l'huile de figue de barbarie, alors que le sujet citait le sérum. Le modèle a mêlé les deux fiches : il parle du sérum mais lui attribue le « contour des yeux » et le flacon de 15 ml, qui appartiennent à l'huile, alors que la fiche du sérum indique 30 ml. Le contrôle des faits a signalé trois éléments, « acides », « garantissant » et le chiffre « 3 », mais pas cette confusion entre deux produits. La relecture humaine reste donc nécessaire.

## 4.2 Mots-clés et hashtags

Le cahier des charges prévoyait une extraction de mots-clés par traitement automatique du langage, avec des bibliothèques comme spaCy ou KeyBERT. Ce choix n'a pas été retenu : ces bibliothèques couvrent mal la darija et alourdissent l'installation. La tâche est confiée au modèle de langage, qui lit le texte dans sa langue.

Le bouton « Mots-clés » d'un contenu envoie la version courante au modèle, avec le gabarit `keywords_hashtags.v1.j2`. Le modèle renvoie jusqu'à huit mots-clés et des hashtags classés en trois familles : marque, niche et général. Le serveur retire les doublons, applique le plafond de la plateforme et soumet les propositions au contrôle des faits.

Pour la variante émotionnelle destinée à Facebook, le modèle a proposé cinq mots-clés, « huile de figue de barbarie », « sérum éclat », « vitamine E », « contour des yeux » et « routine matin », ainsi que trois hashtags, un par famille. Le plafond de trois hashtags fixé pour Facebook est respecté. L'appel a duré 0,9 seconde.

Il n'y a donc pas de NLP local dans le projet. Cette piste est reprise dans les perspectives.

## 4.3 Content Quality Score

Le score de qualité est la fonction qui distingue MarketGen AI d'un simple générateur. Il répond à la question que se pose l'utilisateur devant trois variantes : laquelle choisir, et pourquoi ?

### 4.3.1 Grille et poids

Le score est noté sur 100 et réparti entre six critères (tableau 4.2).

Table: Tableau 4.2 — Grille du Content Quality Score

| Critère | Poids | Question posée |
|---|---|---|
| Clarté du message | 20 | L'accroche et le texte font-ils comprendre l'essentiel ? |
| Pertinence pour la cible | 20 | Le texte répond-il aux besoins et au vocabulaire du public ? |
| Cohérence avec la marque | 15 | Le ton et le vocabulaire sont-ils ceux de la marque ? |
| Appel à l'action | 15 | L'action attendue est-elle concrète ? |
| Lisibilité | 15 | Le texte est-il fluide et bien structuré ? |
| Adaptation à la plateforme | 15 | Le format de la plateforme est-il respecté ? |

La clarté et la pertinence pèsent davantage, car un texte confus ou mal ciblé échoue quelle que soit sa forme.

### 4.3.2 Partie fondée sur des règles

Pour chaque critère, le serveur calcule une fraction entre 0 et 1 à partir de contrôles mesurables, sans appel au modèle (tableau 4.3).

Table: Tableau 4.3 — Contrôles par règles de chaque critère

| Critère | Contrôle effectué |
|---|---|
| Clarté | Accroche présente, dans la limite de longueur, distincte du texte principal |
| Pertinence | Termes des centres d'intérêt et des besoins de l'audience retrouvés dans le texte |
| Marque | Aucun mot à éviter ; au moins un mot conseillé présent |
| Appel à l'action | Présent, commence par un verbe d'action reconnu, suivi d'un complément |
| Lisibilité | Phrases de 20 mots au plus en moyenne, paragraphes de 60 mots au plus, aucun mot à alphabets mêlés |
| Plateforme | Longueur, nombre de hashtags et nombre d'emojis dans les fourchettes de la plateforme |

Quand une information manque, la règle renvoie une note neutre de 0,5 et le dit. C'est le cas dans l'exemple plus bas : aucune audience n'était choisie dans le brief, et le critère de pertinence affiche « Public peu renseigné, note neutre ».

Ces règles sont rapides, gratuites et reproductibles : le même texte reçoit toujours la même note. Mais elles sont limitées. Elles vérifient qu'un appel à l'action commence par un verbe connu, pas qu'il est convaincant.

### 4.3.3 Partie fondée sur le jugement du modèle

Le modèle de langage complète les règles. Le gabarit `analyze.v1.j2` lui demande de noter chaque critère de 0 à 4, où 0 signifie absent ou contradictoire, 2 partiel et 4 excellent, et de justifier chaque note par une courte phrase citant un élément précis du texte.

Trois précautions encadrent ce jugement. Le modèle ne calcule aucun total : il donne six notes, et le serveur fait le calcul. Il ne doit prédire ni ventes ni engagement. Et les trois variantes d'une même plateforme sont évaluées dans un seul appel, ce qui les rend comparables entre elles.

### 4.3.4 Formule

Pour chaque critère, de poids *p*, la note combine la fraction des règles *r* et la note du modèle *g* :

**note du critère = p × (0,4 × r + 0,6 × g / 4)**

Le score total est la somme des six notes. Si le modèle n'a pas pu être consulté, parce que le quota est épuisé ou que l'appel a échoué, la formule se réduit à *p × r* : le score par règles seules reste disponible, et l'interface l'indique.

La pondération de 60 % pour le modèle traduit le fait que la qualité d'un texte est d'abord une affaire de jugement. Les 40 % des règles ancrent ce jugement dans des faits vérifiables et empêchent une note élevée pour un texte hors format.

Le code correspondant tient en quelques lignes :

```python
for key, (label, weight) in RUBRIC.items():
    fraction, comment = rules[key]
    ai = getattr(judgment, key) if judgment else None
    combined = 0.4 * fraction + 0.6 * ai.grade / 4 if ai else fraction
    criteria.append(QualityCriterionRead(
        key=key, label=label, max=weight,
        score=round(weight * combined, 2),
        rule_fraction=fraction, rule_comment=comment,
        ai_grade=ai.grade if ai else None,
        ai_comment=ai.comment if ai else None,
    ))
```

### 4.3.5 Exemple réel de score

La variante informative présentée plus haut a obtenu 78,75 sur 100. La figure 4.1 montre le détail affiché à l'utilisateur.

![Figure 4.1 — Détail du score de qualité d'une variante (78,75 sur 100)](screens/08-score-qualite.png){w=8.6,crop=345:118:857:900}

Le critère le plus faible est l'appel à l'action, avec 8,25 points sur 15. La règle n'a pas reconnu « Essaye » comme verbe d'action en début d'appel et a donné 0,25. Le modèle, lui, a jugé l'appel direct et a donné 3 sur 4. Le calcul est le suivant : 15 × (0,4 × 0,25 + 0,6 × 3 / 4) = 15 × 0,55 = 8,25.

L'interface rappelle sous le détail que ce score « estime la qualité éditoriale » et « ne prédit pas l'engagement ».

## 4.4 Recommandations et optimisation

### 4.4.1 Des conseils tirés du score

Les recommandations découlent directement du score. Tout critère qui obtient moins de 60 % de ses points reçoit un conseil. La priorité est haute sous 40 %, moyenne entre 40 % et 60 %. Le conseil associe une consigne d'action, propre au critère et à la plateforme, et l'observation du modèle. Lire les conseils ne coûte aucun appel au modèle.

Dans l'exemple, l'appel à l'action est à 55 % de ses points. Il reçoit donc un conseil de priorité moyenne (figure 4.2) : « Terminez par un seul verbe d'action suivi d'un complément qui précise la prochaine étape. »

![Figure 4.2 — Recommandation proposée pour le critère le plus faible](screens/09-recommandations.png){w=9.6,crop=345:535:857:900}

### 4.4.2 Une réécriture ciblée

L'utilisateur coche les critères à retravailler, puis clique sur « Optimiser avec l'IA ». Le gabarit `optimize.v1.j2` transmet au modèle le texte, les conseils retenus et une contrainte : ne modifier que ce qui est visé. Si seul l'appel à l'action est coché, l'accroche et le texte principal restent intacts.

Le résultat devient une nouvelle version, marquée « Optimisée avec l'IA ». La version précédente reste dans l'historique avec sa note. Rien n'est écrasé, et l'utilisateur peut comparer.

### 4.4.3 Exemple réel d'optimisation

Dans le scénario, l'optimisation a duré 3,8 secondes côté utilisateur. L'appel à l'action est passé de « Essaye-le maintenant » à « Commandez-le maintenant ». L'accroche, le texte principal et les hashtags sont inchangés. Le score est passé de 78,75 à 89,25 (figure 4.3).

![Figure 4.3 — Historique d'un contenu après optimisation](screens/11-historique.png){w=9.6,crop=345:430:857:900}

Le tableau 4.4 détaille l'évolution par critère.

Table: Tableau 4.4 — Score par critère avant et après optimisation

| Critère | Version 1 | Version 2 | Règles (v1 → v2) | Modèle (v1 → v2) |
|---|---|---|---|---|
| Clarté du message | 17 | 20 | 1 → 1 | 3 → 4 |
| Pertinence pour la cible | 13 | 16 | 0,5 → 0,5 | 3 → 4 |
| Cohérence avec la marque | 12,75 | 15 | 1 → 1 | 3 → 4 |
| Appel à l'action | 8,25 | 15 | 0,25 → 1 | 3 → 4 |
| Lisibilité | 12,75 | 12,75 | 1 → 1 | 3 → 3 |
| Adaptation à la plateforme | 15 | 10,5 | 1 → 1 | 4 → 2 |
| **Total** | **78,75** | **89,25** | | |

Ce tableau appelle une lecture prudente. L'appel à l'action progresse bien pour la raison attendue : la règle reconnaît désormais un verbe d'action suivi d'un complément. Mais quatre autres critères ont changé alors que le texte n'a pas bougé. La clarté, la pertinence et la marque gagnent un point chez le modèle, et l'adaptation à la plateforme en perd deux. Sur ce dernier critère, le modèle a justifié sa note par un manque d'emojis, alors que le texte en contient trois : c'est une erreur de jugement. La seconde évaluation a été faite par un nouvel appel, et le modèle n'a pas rendu exactement le même jugement sur un texte presque identique.

Deux conclusions en découlent. La part du gain qui vient réellement de l'optimisation est celle de l'appel à l'action, soit 6,75 points. Et le jugement du modèle varie d'un appel à l'autre : c'est la raison pour laquelle 40 % du score reposent sur des règles stables, et une limite du score discutée en fin de rapport.
