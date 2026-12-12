# ruff: noqa: E501 — les lignes des tableaux Markdown ne peuvent pas être coupées.
"""Textes des pages légales.

L'identité de l'éditeur et de l'hébergeur vient des variables d'environnement LEGAL_*
(voir .env.example) : rien n'est inventé ici. Une information absente est signalée sur
la page, pour être complétée avant la mise en ligne.
"""

import os

UPDATED_ON = "11 décembre 2026"

# variable d'environnement -> libellé affiché
IDENTITY_FIELDS = {
    "LEGAL_PUBLISHER_NAME": "Éditeur du site",
    "LEGAL_PUBLISHER_STATUS": "Forme juridique et immatriculation",
    "LEGAL_PUBLISHER_ADDRESS": "Adresse de l'éditeur",
    "LEGAL_PUBLICATION_DIRECTOR": "Responsable de la publication",
    "LEGAL_CONTACT_EMAIL": "Adresse e-mail de contact",
    "LEGAL_HOST_NAME": "Hébergeur",
    "LEGAL_HOST_ADDRESS": "Adresse de l'hébergeur",
    "LEGAL_JURISDICTION": "Droit applicable",
    "LEGAL_PRIVACY_AUTHORITY": "Autorité de protection des données",
}

MISSING = "*non renseigné*"


def identity() -> dict[str, str]:
    return {name: os.getenv(name, "").strip() for name in IDENTITY_FIELDS}


def missing_fields() -> list[str]:
    return [name for name, value in identity().items() if not value]


def _value(values: dict[str, str], name: str) -> str:
    return values[name] or MISSING


def mentions() -> str:
    v = identity()
    return f"""
### Éditeur du site

- **Éditeur** : {_value(v, "LEGAL_PUBLISHER_NAME")}
- **Forme juridique et immatriculation** : {_value(v, "LEGAL_PUBLISHER_STATUS")}
- **Adresse** : {_value(v, "LEGAL_PUBLISHER_ADDRESS")}
- **Responsable de la publication** : {_value(v, "LEGAL_PUBLICATION_DIRECTOR")}
- **Contact** : {_value(v, "LEGAL_CONTACT_EMAIL")}

### Hébergement

- **Hébergeur** : {_value(v, "LEGAL_HOST_NAME")}
- **Adresse** : {_value(v, "LEGAL_HOST_ADDRESS")}

### Propriété intellectuelle

Le nom MarketGen AI, l'interface et le code de l'application appartiennent à l'éditeur.
Les profils de marque que vous saisissez et les contenus générés à partir de vos briefs
restent les vôtres : vous pouvez les utiliser, les modifier et les publier librement.

### Contenus générés par l'intelligence artificielle

Les textes proposés par MarketGen AI sont produits par des modèles d'intelligence
artificielle. Ils peuvent contenir des erreurs, des approximations ou des affirmations
inexactes. Relisez et vérifiez chaque contenu avant de le publier : vous restez responsable
de ce que vous diffusez.
"""


def privacy() -> str:
    v = identity()
    return f"""
Cette politique décrit les données que MarketGen AI traite, pourquoi, et avec qui elles sont
partagées. Responsable du traitement : {_value(v, "LEGAL_PUBLISHER_NAME")} — contact :
{_value(v, "LEGAL_CONTACT_EMAIL")}.

### Données traitées

| Donnée | Pourquoi |
| --- | --- |
| Nom, adresse e-mail, mot de passe (stocké uniquement sous forme d'empreinte chiffrée) | Créer votre compte et vous connecter |
| Adresse IP à l'inscription et lors des échecs de connexion | Limiter les abus : créations de comptes en série, essais de mots de passe |
| Profils de marque, audiences, produits, briefs | Générer des contenus fidèles à votre marque |
| Contenus générés et leurs versions | Les retrouver dans votre bibliothèque |
| Journal technique des appels à l'IA (date, modèle, volume, coût estimé — sans le texte) | Suivre l'usage et plafonner la dépense |

Aucune donnée n'est vendue. Aucune publicité n'est affichée et aucun outil de suivi
publicitaire n'est utilisé.

### Vos textes sont envoyés à des fournisseurs d'IA

Pour générer un contenu ou analyser une marque, MarketGen AI envoie le texte de votre
brief et de votre profil de marque (nom, secteur, description, ton, audiences, produits)
à un fournisseur de modèles d'intelligence artificielle, qui renvoie le texte généré.
Selon la disponibilité des services, ce fournisseur est :

- **Google** (API Gemini) — fournisseur principal ;
- **Groq** — fournisseur de secours ;
- **OpenRouter** — fournisseur de secours, qui relaie lui-même la demande à l'éditeur du
  modèle utilisé.

Votre nom, votre adresse e-mail et votre mot de passe ne leur sont jamais transmis. Ces
fournisseurs traitent les textes sur leurs propres serveurs, qui peuvent être situés hors
de votre pays, et selon leurs propres conditions ; certaines offres gratuites autorisent
le fournisseur à réutiliser les textes pour améliorer ses services. **Ne saisissez donc pas
d'informations confidentielles ou de données personnelles de tiers dans vos briefs.**

### Autres destinataires

- L'hébergeur de l'application ({_value(v, "LEGAL_HOST_NAME")}), qui stocke la base de données.
- Le service d'envoi d'e-mails, pour les codes de vérification et de réinitialisation.

### Durée de conservation

- Compte, marques et contenus : tant que votre compte existe.
- Échecs de connexion : 24 heures.
- Codes envoyés par e-mail : 30 minutes de validité.
- Sauvegardes de la base : 14 jours.

### Cookies

MarketGen AI n'utilise qu'un cookie strictement nécessaire, qui garde votre session
ouverte sur votre navigateur. Il n'y a ni cookie publicitaire ni mesure d'audience.

### Vos droits

Vous pouvez supprimer vous-même votre compte et toutes ses données depuis la page
« Mon compte » de l'application : la suppression est immédiate et définitive. Vous pouvez
aussi demander l'accès à vos données ou leur rectification en écrivant à
{_value(v, "LEGAL_CONTACT_EMAIL")}. Vous pouvez
aussi saisir l'autorité de protection des données compétente :
{_value(v, "LEGAL_PRIVACY_AUTHORITY")}.
"""


def terms() -> str:
    v = identity()
    return f"""
### 1. Objet

MarketGen AI est un service en ligne qui aide à rédiger des contenus marketing pour les
réseaux sociaux à partir d'un profil de marque et d'un brief. L'utilisation du service
vaut acceptation des présentes conditions.

### 2. Compte

Vous créez un compte avec une adresse e-mail valide, que vous confirmez par un code. Vous
êtes responsable de la confidentialité de votre mot de passe et de l'usage fait de votre
compte. Un compte par personne ; la création de comptes en série est interdite.

### 3. Utilisation du service

Le service est fourni avec des limites d'usage (nombre d'appels à l'IA par jour et par
compte, plafond global quotidien). Il est interdit de l'utiliser pour produire des
contenus illicites, trompeurs, haineux ou portant atteinte aux droits de tiers, de
contourner les limites techniques ou de perturber son fonctionnement.

### 4. Contenus générés

Les contenus sont produits par des modèles d'intelligence artificielle fournis par des
tiers (Google, Groq, OpenRouter). Ils peuvent être inexacts ou inadaptés : vous devez les
relire, les vérifier et vous assurer qu'ils respectent la loi et les règles de chaque
réseau social avant de les publier. Vous êtes seul responsable des contenus que vous
diffusez.

### 5. Disponibilité

Le service dépend de fournisseurs tiers et peut être interrompu, ralenti ou limité sans
préavis. L'éditeur ne garantit ni la disponibilité continue du service ni un résultat
commercial.

### 6. Responsabilité

Dans les limites permises par la loi, l'éditeur ne peut être tenu responsable des
dommages indirects liés à l'utilisation du service ou des contenus générés.

### 7. Suspension et suppression

L'éditeur peut suspendre un compte en cas de non-respect de ces conditions. Vous pouvez
supprimer votre compte et vos données à tout moment depuis la page « Mon compte ».

### 8. Données personnelles

Le traitement de vos données est décrit dans la politique de confidentialité.

### 9. Modification et droit applicable

Ces conditions peuvent évoluer ; la date de mise à jour figure en haut de la page. Droit
applicable et tribunaux compétents : {_value(v, "LEGAL_JURISDICTION")}.
"""


def contact() -> str:
    v = identity()
    email = v["LEGAL_CONTACT_EMAIL"]
    address = f"[{email}](mailto:{email})" if email else MISSING
    return f"""
Pour toute question sur le service, votre compte ou vos données personnelles
(accès, rectification, suppression) :

- **E-mail** : {address}
- **Adresse postale** : {_value(v, "LEGAL_PUBLISHER_ADDRESS")}

Précisez l'adresse e-mail de votre compte dans votre message.
"""


SECTIONS = {
    "Mentions légales": mentions,
    "Politique de confidentialité": privacy,
    "Conditions générales d'utilisation": terms,
    "Contact": contact,
}
