#* Limites et perspectives

## Limites

**Fonctions non réalisées.** Le tableau de bord des performances (M9) n'existe pas : ni import de fichier, ni indicateurs, ni graphiques. Les campagnes ne sont pas gérées, et l'historique ne propose pas de comparaison côte à côte de deux versions. Le calendrier ne publie rien automatiquement et n'a ni vue par semaine ni glisser-déposer.

**Publication sur les réseaux.** La liaison avec Facebook et Instagram est programmée et testée avec des réponses simulées, mais aucune connexion ni publication réelle n'a abouti, faute d'application Meta validée. Cette fonction ne peut pas être présentée comme opérationnelle.

**Fiabilité du score.** Le jugement du modèle varie d'un appel à l'autre : dans l'exemple du chapitre 4, quatre critères ont changé de note sur un texte inchangé. Le score n'a pas été comparé à l'avis d'évaluateurs humains et ne prédit pas l'engagement réel. Les scores observés se concentrent entre 78 et 94.

**Contrôle des faits.** Il repose sur un lexique. Il ne voit pas une erreur de fond, comme la confusion entre deux fiches produit relevée dans l'exemple.

**Langues.** La qualité des textes en darija et en arabe n'a pas été évaluée par des locuteurs. L'interface n'existe qu'en français.

**Évaluation.** L'évaluation porte sur vingt briefs et une seule marque. Une seule optimisation a été mesurée. La couverture de code des tests n'a pas été mesurée.

**Dépendance aux fournisseurs.** L'application dépend d'offres gratuites : trois briefs sur vingt ont échoué pour cette raison lors d'une passe d'évaluation.

**Exploitation.** L'application n'a été ni déployée ni éprouvée avec plusieurs utilisateurs simultanés.

## Perspectives

À court terme, trois travaux sont prioritaires. Le premier est de stabiliser le score : fixer la température à zéro, faire la moyenne de plusieurs jugements, ou ne réévaluer après optimisation que les critères modifiés. Le deuxième est de valider le score par une étude avec des évaluateurs humains, y compris en darija. Le troisième est d'élargir l'évaluation à plusieurs marques et de mesurer l'optimisation sur un échantillon suffisant.

À moyen terme, le tableau de bord des performances fermerait la boucle : importer les résultats réels des publications permettrait de vérifier si un score élevé annonce un meilleur engagement, et d'ajuster les poids de la grille. La publication automatique demande d'abord la validation de l'application auprès de Meta, puis un planificateur côté serveur.

À plus long terme, d'autres pistes sont ouvertes : un contrôle des faits confié au modèle plutôt qu'à un lexique, une extraction locale des mots-clés, la gestion des campagnes, une interface en arabe et le déploiement pour de premiers utilisateurs.

#* Conclusion générale

Ce projet avait pour but de construire une application intelligente complète, qui aide une petite entreprise à produire son contenu marketing et à en maîtriser la qualité.

L'objectif principal est atteint. MarketGen AI génère trois variantes de texte par plateforme, pour sept plateformes et quatre langues, à partir d'un profil de marque saisi une seule fois. Chaque texte est noté sur 100 selon une grille de six critères, expliqué, puis amélioré à la demande par une réécriture ciblée. L'application gère aussi les mots-clés, les visuels, le calendrier et l'export. Elle s'installe en une commande et repose sur 280 tests automatisés.

Trois choix de conception se sont révélés décisifs. Le premier est la passerelle unique vers les modèles de langage : elle a permis de changer plusieurs fois de fournisseur sans toucher au reste du code, et de garantir que toute réponse affichée a été validée. Lors de l'évaluation, les 37 réponses reçues étaient valides dès le premier essai. Le deuxième est le score hybride, qui associe des règles vérifiables au jugement d'un modèle. Le troisième est de laisser la décision à l'utilisateur : le système signale, conseille et propose, mais ne publie ni ne modifie rien sans lui.

Le projet a aussi montré les limites de l'approche. Un modèle de langage ne juge pas deux fois de la même façon, et un score de qualité n'a de valeur que s'il est confronté à des évaluateurs humains et à des résultats réels. Le tableau de bord des performances et la publication automatique, prévus au cahier des charges, n'ont pas été réalisés.

Sur le plan de la formation, ce travail nous a fait pratiquer l'ensemble de la chaîne d'une application intelligente : conception d'une API, modélisation des données, intégration de modèles de langage, écriture de prompts, tests, conteneurisation et travail en équipe sur un dépôt commun. Il nous a surtout appris qu'intégrer un modèle de langage dans un produit est moins une affaire d'appel à une API que de contrôle : valider ce que le modèle renvoie, mesurer ce qu'il produit, et dire clairement ce que l'on ne sait pas encore.
