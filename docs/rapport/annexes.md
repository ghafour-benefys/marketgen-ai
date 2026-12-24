#* Annexes

## Annexe A — Guide d'installation

L'installation demande Docker Desktop et Git. Aucune installation de Python n'est nécessaire sur la machine.

**1. Récupérer le code.**

```
git clone https://github.com/ghafour-benefys/marketgen-ai.git
cd marketgen-ai
```

**2. Créer le fichier de configuration.**

```
cp .env.example .env
```

Pour utiliser les fonctions d'IA, renseigner dans `.env` au moins une clé de fournisseur, `GROQ_API_KEY` ou `GEMINI_API_KEY`. Les deux fournisseurs proposent une offre gratuite. Sans clé, l'application démarre, mais la génération renvoie un message d'erreur.

**3. Lancer l'application.**

```
docker compose up -d --build
```

Trois services démarrent : la base de données, l'API et l'interface. Les migrations de la base s'appliquent seules.

**4. Créer la marque de démonstration.**

```
docker compose exec api python -m scripts.seed_demo
```

Le script crée un compte vérifié et la marque « Éclat Atlas », avec deux audiences et trois produits. Il affiche l'adresse et le mot de passe du compte.

**5. Ouvrir l'application.** L'interface est disponible à l'adresse http://localhost:8501. Si ce port est occupé, la variable `STREAMLIT_PORT` du fichier `.env` permet d'en choisir un autre.

**6. Lancer les tests.**

```
docker compose exec api pytest -q
```

La suite s'exécute en cinq minutes environ. Pour arrêter l'application : `docker compose down`.

## Annexe B — Prompts complets

Les six gabarits de prompts et leurs deux fragments communs sont reproduits tels qu'ils figurent dans le dossier `backend/app/ai/prompts`. La ligne `---USER---` sépare le message système du message utilisateur. Les expressions entre accolades sont remplacées à l'exécution.

### B.1 Fragment commun : règles sur les faits

@include backend/app/ai/prompts/_facts_rules.j2

### B.2 Fragment commun : règles de génération

@include backend/app/ai/prompts/_generation_rules.j2

### B.3 Brand Brief

@include backend/app/ai/prompts/brand_brief.v1.j2

### B.4 Génération de contenu

@include backend/app/ai/prompts/generate_post.v1.j2

### B.5 Raccourcissement

@include backend/app/ai/prompts/shorten_post.v1.j2

### B.6 Mots-clés et hashtags

@include backend/app/ai/prompts/keywords_hashtags.v1.j2

### B.7 Analyse de la qualité

@include backend/app/ai/prompts/analyze.v1.j2

### B.8 Optimisation ciblée

@include backend/app/ai/prompts/optimize.v1.j2

## Annexe C — Extrait du schéma SQL

L'extrait suivant est produit par l'outil `pg_dump` sur la base de l'application. Il couvre les quatre tables du cycle de vie d'un contenu : le contenu, ses versions, le score et les recommandations.

```sql
CREATE TABLE public.contents (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    brief_id uuid NOT NULL,
    platform character varying(50) NOT NULL,
    content_type character varying(50) NOT NULL,
    variant_type character varying(50),
    title character varying(255) DEFAULT '' NOT NULL,
    current_version_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.content_versions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    content_id uuid NOT NULL,
    version_no integer NOT NULL,
    hook text DEFAULT '' NOT NULL,
    body text NOT NULL,
    cta character varying(255),
    hashtags jsonb DEFAULT '[]' NOT NULL,
    keywords jsonb DEFAULT '[]' NOT NULL,
    extras jsonb DEFAULT '{}' NOT NULL,
    source character varying(30) NOT NULL,
    llm_call_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.quality_scores (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    version_id uuid NOT NULL,
    total numeric(5,2) NOT NULL,
    criteria jsonb DEFAULT '{}' NOT NULL,
    rubric_version character varying(20) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.recommendations (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    version_id uuid NOT NULL,
    category character varying(50) NOT NULL,
    message text NOT NULL,
    severity character varying(20) NOT NULL,
    applied boolean DEFAULT false NOT NULL
);

ALTER TABLE ONLY public.content_versions
    ADD CONSTRAINT uq_content_versions_content_id
    UNIQUE (content_id, version_no);

ALTER TABLE ONLY public.content_versions
    ADD CONSTRAINT fk_content_versions_content_id_contents
    FOREIGN KEY (content_id) REFERENCES public.contents(id)
    ON DELETE CASCADE;

ALTER TABLE ONLY public.contents
    ADD CONSTRAINT fk_contents_brief_id_briefs
    FOREIGN KEY (brief_id) REFERENCES public.briefs(id)
    ON DELETE CASCADE;

ALTER TABLE ONLY public.contents
    ADD CONSTRAINT fk_contents_current_version_id_content_versions
    FOREIGN KEY (current_version_id)
    REFERENCES public.content_versions(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.quality_scores
    ADD CONSTRAINT fk_quality_scores_version_id_content_versions
    FOREIGN KEY (version_id) REFERENCES public.content_versions(id)
    ON DELETE CASCADE;

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT fk_recommendations_version_id_content_versions
    FOREIGN KEY (version_id) REFERENCES public.content_versions(id)
    ON DELETE CASCADE;
```

L'extrait a été mis en forme pour la lecture : les colonnes de `content_versions` sont regroupées, les valeurs par défaut sont abrégées, et les index ainsi que les clés primaires sont omis. La contrainte d'unicité sur le couple contenu et numéro de version garantit qu'un contenu n'a jamais deux versions de même numéro. Les suppressions en cascade assurent qu'effacer un contenu efface ses versions, leurs scores et leurs recommandations.
