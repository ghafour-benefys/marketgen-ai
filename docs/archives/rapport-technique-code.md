# MarketGen AI — Rapport technique du code

**17 décembre 2026.** Ce rapport explique comment le code est organisé et comment FastAPI et
Streamlit sont utilisés. Les extraits viennent du dépôt ; certains sont raccourcis.

## 1. Vue d'ensemble

L'application est faite de deux programmes Python séparés et d'une base de données, lancés
par Docker Compose.

| Service | Rôle | Taille |
|---|---|---|
| `api` | FastAPI : règles métier, sécurité, appels aux modèles d'IA, accès à la base | 6 835 lignes, 51 routes |
| `streamlit` | Streamlit : écrans, formulaires, affichage | 4 169 lignes, 8 pages |
| `db` | PostgreSQL 16 | 20 tables |

La règle de base : **Streamlit ne touche jamais la base ni les modèles d'IA**. Il envoie des
requêtes HTTP à l'API, avec un jeton. Toutes les clés restent dans l'API.

```text
Navigateur  →  Streamlit (8501)  →  FastAPI (8000)  →  PostgreSQL
                                          ├→  Groq, Gemini, OpenRouter
                                          └→  Meta (Facebook, Instagram)
```

## 2. Organisation des dossiers

```text
backend/app/
  main.py            création de l'application FastAPI
  core/              configuration, base de données, sécurité, e-mails
  ai/                passerelle IA, fournisseurs, prompts, contrôle des faits, images
  modules/
    auth/            comptes, connexion, jetons
    brands/          marques, produits, audiences, Brand Brief
    content/         briefs, génération, versions, images, mots-clés, export
    calendar/        dates de publication et statuts
    social/          liaison Facebook / Instagram et publication
streamlit_app/
  Home.py            page d'accueil
  api_client.py      toutes les requêtes HTTP vers l'API
  pages/             une page par fichier
  ui/                barre latérale, composants, styles
```

Chaque module de `modules/` contient les mêmes quatre fichiers :

| Fichier | Contenu |
|---|---|
| `router.py` | Les routes HTTP : elles reçoivent la requête et appellent le service |
| `service.py` | La logique métier et les requêtes à la base |
| `models.py` | Les tables (SQLAlchemy) |
| `schemas.py` | Les formats d'entrée et de sortie (Pydantic) |

## 3. FastAPI : le serveur

### 3.1 Création de l'application

`main.py` crée l'application, branche les cinq routeurs sous le préfixe `/api/v1` et ferme la
documentation en production.

```python
def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        lifespan=lifespan,
        docs_url="/docs" if settings.enable_docs else None,
    )
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(brands_router, prefix=settings.api_prefix)
    app.include_router(content_router, prefix=settings.api_prefix)
    app.include_router(calendar_router, prefix=settings.api_prefix)
    app.include_router(social_router, prefix=settings.api_prefix)
    return app
```

### 3.2 Une route

Une route est une fonction `async` décorée. Elle ne contient presque rien : elle délègue au
service.

```python
router = APIRouter(prefix="/brands", tags=["brands"])

@router.post("", response_model=BrandRead, status_code=status.HTTP_201_CREATED)
async def create_brand(payload: BrandCreate, user: CurrentUser, db: DbSession):
    return await service.create_brand(db, user.id, payload)
```

Trois choses se passent automatiquement :

- `payload: BrandCreate` : FastAPI lit le JSON reçu et le valide. Si un champ manque ou est
  trop long, il répond 422 sans exécuter la fonction.
- `response_model=BrandRead` : la réponse est filtrée par ce schéma. Un champ absent du schéma
  (par exemple un mot de passe haché) ne peut pas sortir par erreur.
- `user` et `db` : ce sont des dépendances, expliquées ci-dessous.

### 3.3 L'injection de dépendances

C'est le mécanisme le plus utilisé du projet. Une dépendance est une fonction que FastAPI
appelle avant la route, et dont il passe le résultat en paramètre.

**La session de base de données** : une session par requête, fermée à la fin.

```python
async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session

DbSession = Annotated[AsyncSession, Depends(get_db)]
```

**L'utilisateur connecté** : la dépendance lit l'en-tête `Authorization`, vérifie le jeton JWT
et renvoie l'utilisateur, ou répond 401.

```python
async def get_current_user(credentials, db: DbSession) -> User:
    if credentials is None:
        raise _unauthorized("Authentification requise.")
    return await _user_from_token(db, credentials.credentials, "access")

CurrentUser = Annotated[User, Depends(get_current_user)]
```

**La marque de l'URL, si elle appartient à l'utilisateur** : cette dépendance s'appuie sur les
deux précédentes. C'est elle qui cloisonne les données entre comptes.

```python
async def get_current_brand(brand_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Brand:
    brand = await get_brand(db, brand_id, user.id)
    if brand is None:
        raise HTTPException(status_code=404, detail="Marque introuvable.")
    return brand

CurrentBrand = Annotated[Brand, Depends(get_current_brand)]
```

Elle répond 404 et non 403, pour ne pas révéler qu'une marque existe chez quelqu'un d'autre.
Une route protégée s'écrit alors en une ligne :

```python
@router.get("/{brand_id}", response_model=BrandRead)
async def get_brand(brand: CurrentBrand):
    return brand
```

Le même principe sert pour la passerelle IA (`Gateway`), le plafond d'appels (`AIQuota`), le
service d'images et le client Meta.

### 3.4 Les schémas Pydantic

Chaque entrée et chaque sortie a un schéma. Les contraintes sont déclarées, pas programmées.

```python
class BrandUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    tone: Tone | None = None
    languages: list[Language] | None = Field(default=None, min_length=1)
```

Pydantic sert aussi à valider la réponse du modèle d'IA : le JSON renvoyé doit correspondre
au schéma attendu, sinon un appel de réparation est fait.

### 3.5 La base de données

Les tables sont des classes SQLAlchemy 2, avec des types annotés. Le moteur est asynchrone
(pilote `asyncpg`).

```python
class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    languages: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    brand_guidelines: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
```

- `ondelete="CASCADE"` : supprimer un compte supprime ses marques, puis leurs contenus.
- `JSONB` et `ARRAY` : pour les données souples, sans table supplémentaire.
- Le schéma évolue par 14 migrations Alembic, jamais à la main.

### 3.6 L'asynchrone, utilisé pour de bon

Une génération pour 3 réseaux lance 3 appels au modèle **en même temps**, et non l'un après
l'autre.

```python
generations = await run_with_timeout(
    asyncio.gather(
        *(
            generate_for_platform(gateway, context, platform, variant_types, user_id)
            for platform in brief.platforms
        )
    )
)
```

Juste avant, le code fait `await db.commit()` pour libérer la connexion à la base pendant
l'attente des modèles.

### 3.7 Les erreurs

Les erreurs métier sont des exceptions Python. Un gestionnaire déclaré une fois dans
`main.py` les transforme en réponse HTTP lisible.

```python
@app.exception_handler(AIError)
async def ai_error_handler(_: Request, error: AIError) -> JSONResponse:
    return JSONResponse(status_code=error.status_code, content={"detail": error.message})
```

Le code métier n'a donc jamais à fabriquer de réponse HTTP : il lève `AIError` ou
`SocialError`, avec un message en français prêt à afficher.

### 3.8 La couche IA

Toutes les demandes au modèle passent par un seul objet, la passerelle (`ai/gateway.py`).
Pour chaque tâche, elle :

1. construit le prompt à partir d'un gabarit Jinja2 (`ai/prompts/*.j2`) ;
2. appelle la chaîne de fournisseurs (`ai/providers.py`) : Groq, puis Gemini, puis OpenRouter ;
3. valide le JSON reçu avec Pydantic, avec une réparation au plus ;
4. enregistre l'appel dans la table `llm_calls` (modèle, jetons, coût, durée).

Le service applique ensuite les contrôles : faits absents de la fiche produit
(`ai/facts.py`) et longueurs par réseau (`ai/rules.py`, `platform_rules.yaml`).

## 4. Streamlit : l'interface

### 4.1 Le principe de Streamlit

Streamlit n'a ni HTML ni JavaScript à écrire. Une page est un script Python **relancé du début
à la fin à chaque action** de l'utilisateur (clic, saisie). Deux conséquences guident tout le
code de l'interface :

- ce qui doit survivre d'un passage à l'autre est rangé dans `st.session_state` ;
- chaque page commence par les mêmes vérifications, regroupées dans une fonction.

### 4.2 Un seul fichier parle à l'API

`api_client.py` contient toutes les requêtes HTTP (bibliothèque `httpx`). Les pages n'écrivent
jamais d'URL. Une fonction centrale ajoute le jeton et gère son expiration.

```python
def _request(method, path, *, json=None, params=None, auth=True, raw=False):
    if auth and not is_authenticated():
        raise ApiError(MSG_SESSION_EXPIRED, 401)

    response = send()                      # ajoute « Authorization: Bearer … »
    if response.status_code == 401 and auth:
        if _refresh_session():             # jeton expiré : on le renouvelle une fois
            response = send()
        if response.status_code == 401:
            logout()
            raise ApiError(MSG_SESSION_EXPIRED, 401)

    if response.is_success:
        return None if response.status_code == 204 else response.json()
    raise ApiError(_error_message(response), response.status_code)
```

Chaque action de l'API devient ensuite une petite fonction :

```python
def social_status(brand_id: str) -> dict[str, Any]:
    return _request("GET", f"/brands/{brand_id}/social")
```

### 4.3 Le début de chaque page

`ui/shell.py` fournit `setup_page`, appelée en première ligne de chaque page connectée. Elle
applique le thème, rouvre la session, vérifie l'utilisateur, charge ses marques et dessine la
barre latérale.

```python
def setup_page(current: str, title: str | None = None) -> PageContext:
    apply_theme(title or current)
    if not api.restore_session():        # session en mémoire, sinon cookie (après un F5)
        st.switch_page(LOGIN_PAGE)
    api.sync_session_cookie()

    user = st.session_state.get("user") or call(api.me)
    brands = call(api.list_brands, default=[])
    active = _sidebar(current, user, brands)
    return PageContext(user=user, brands=brands, active_brand=active)
```

Une page commence donc ainsi :

```python
ctx = shell.setup_page("Réseaux")
ui.page_header("Réseaux", "Connectez-vous avec votre compte Instagram ou Facebook…")
brand = ctx.active_brand
```

### 4.4 Les erreurs côté interface

Les pages n'utilisent pas `try / except`. Elles passent par `shell.call`, qui affiche le
message de l'API et renvoie une valeur par défaut. Une session expirée renvoie à l'écran de
connexion.

```python
def call(function, *args, default=None):
    try:
        return function(*args)
    except api.ApiError as error:
        if error.session_expired:
            go_to_login(error.message)
        api.show_error(error)
        return default
```

### 4.5 Garder un état entre deux passages

L'assistant de création de marque a 4 étapes. Comme le script est relancé à chaque clic,
l'étape en cours et les réponses déjà données sont gardées dans `st.session_state`.

```python
def _wizard() -> dict[str, Any]:
    if "wizard" not in st.session_state:
        st.session_state["wizard"] = {"step": 0, "error": None, "data": {...}}
    return st.session_state["wizard"]
```

### 4.6 La session après un rechargement

`st.session_state` est vidé quand l'utilisateur recharge la page (F5). Pour ne pas le
déconnecter, le jeton de rafraîchissement est gardé dans un cookie limité au site. Au
chargement, `restore_session` relit ce cookie et demande un nouveau jeton d'accès à l'API.

### 4.7 L'apparence

Streamlit a un style par défaut. Le projet le remplace par une feuille `ui/styles.css` et des
composants maison (`ui/components.py` : en-tête de page, badges, cartes, états vides) qui
produisent du HTML affiché avec `st.markdown`. Toute donnée saisie par l'utilisateur est
échappée (`html.escape`) avant d'être insérée.

## 5. Un parcours complet : générer un contenu

1. **Streamlit, page Studio.** L'utilisateur remplit le brief et clique sur « Générer ». La
   page appelle `api.create_brief(...)` puis `api.generate_brief(brief_id)`.
2. **`api_client.py`.** Envoie `POST /api/v1/briefs/{id}/generate` avec le jeton.
3. **FastAPI, dépendances.** `CurrentUser` vérifie le jeton ; `OwnedBrief` vérifie que le brief
   appartient à l'utilisateur ; `AIQuota` vérifie les plafonds d'appels et de dépense.
4. **Route.** Elle appelle `service.generate_brief(...)`.
5. **Service.** Il prépare le contexte (marque, produit, audience), puis lance un appel par
   réseau en parallèle.
6. **Passerelle IA.** Gabarit Jinja2, chaîne de fournisseurs, validation du JSON, journal.
7. **Contrôles.** Faits comparés à la fiche produit, longueurs, darija.
8. **Base.** Les contenus et leur première version sont enregistrés.
9. **Réponse.** FastAPI renvoie la liste, filtrée par `ContentRead`, avec le code 201.
10. **Streamlit.** La page affiche les variantes par réseau, avec leurs avertissements.

## 6. Les tests

Les dépendances de FastAPI rendent les tests simples : on remplace une dépendance par une
fausse, sans modifier le code de l'application.

```python
app.dependency_overrides[get_db] = override_get_db            # base de test
app.dependency_overrides[get_llm_provider] = lambda: fake_llm  # faux modèle
app.dependency_overrides[get_meta_client] = lambda: None       # pas de Meta
```

Les 207 tests appellent ainsi les vraies routes, avec une vraie base PostgreSQL de test, mais
sans jamais payer un appel à un modèle ni contacter Meta.

## 7. Ce qu'il faut retenir

| Choix | Ce qu'il apporte |
|---|---|
| API et interface séparées | Les clés et les règles restent sur le serveur ; l'interface est remplaçable |
| Routeur, service, modèles, schémas | Chaque fichier a un seul rôle ; on sait où chercher |
| Injection de dépendances | Authentification et cloisonnement écrits une fois ; tests faciles |
| Schémas Pydantic | Entrées, sorties et réponses de l'IA validées automatiquement |
| Asynchrone | Les réseaux sont générés en parallèle |
| Un seul client HTTP côté Streamlit | Jeton, renouvellement et erreurs gérés à un seul endroit |
| `setup_page` et `shell.call` | Chaque page démarre et échoue de la même façon |

Limites du choix Streamlit : le script relancé à chaque action rend les écrans très
interactifs plus lourds à écrire, et l'apparence demande du CSS ajouté à la main.
