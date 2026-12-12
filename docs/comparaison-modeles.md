# Comparaison des modèles — 12 décembre 2026

Mêmes demandes envoyées à chaque modèle, seul dans la chaîne, par l'application réelle :
Brand Brief puis post Instagram (trois variantes) en français, en darija et en anglais,
pour la marque de démonstration Éclat Atlas et sa fiche produit « Sérum Éclat ».
La règle « aucun fait inventé » et la vérification après génération étaient actives.

Fiche produit utilisée : sérum visage à l'huile d'argan et à l'huile de pépins de figue
de barbarie, flacon de 30 ml ; bénéfices : hydrate, illumine le teint, texture légère non
grasse ; points de vente : boutique en ligne de la marque, parapharmacies ; prix : 249.00
(sans devise).

## Résultat

| Critère | Groq `openai/gpt-oss-120b` | Gemini `gemini-3.8-flash` | Gemini `gemini-3.5-flash-lite` |
| --- | --- | --- | --- |
| Demandes abouties | 4 sur 4 | 1 sur 4 (quota du jour atteint) | 1 sur 4 (503 sur les trois posts) |
| Durée | 1,9 à 3,1 s | 37 s | 3,8 s (Brand Brief) |
| Jetons (entrée / sortie) par post | 2 218 à 2 236 / 804 à 1 071 | 2 203 / 1 165 | — |
| Qualité du français | Correct, plus emphatique ; un hashtag tronqué (`figuedebarbari`) | Plus naturel et plus fidèle à la fiche | — |
| Darija | Alphabet arabe sans mot mélangé, mais des tournures d'arabe standard (« اشترِ الآن », « اكتشف التفاصيل ») | Non obtenue aujourd'hui (quota) | Non obtenue (503) |
| Faits inventés | « riche en nutriments », « غني بفيتامينات » (vitamines), « الصيدليات » (pharmacies au lieu de parapharmacies), « 249 MAD » et « 249 USD » (devise absente de la fiche) ; le Brand Brief propose « Promotion exclusive » et « Témoignage d'une utilisatrice » | Aucun dans le post français | Aucun dans le Brand Brief |
| Quota gratuit quotidien | 1 000 requêtes et 200 000 jetons par jour, 30 requêtes et 8 000 jetons par minute (page officielle Groq) | 20 requêtes par jour (message de l'API ; la page officielle ne publie pas le chiffre et renvoie à AI Studio) | Non publié ; non mesuré |

Avec environ 3 100 jetons par génération, 200 000 jetons par jour chez Groq représentent
une soixantaine de générations d'un réseau par jour, tous utilisateurs confondus.
OpenRouter, pour les modèles « :free » : 20 requêtes par minute et 50 par jour, ou 1 000
par jour après l'achat d'au moins 10 crédits (page officielle).

Sources lues le 12 décembre 2026 : <https://console.groq.com/docs/rate-limits> (le tableau
lu peut être celui de l'offre « Developer » : à confirmer dans la console Groq),
<https://aistudio.google.com/docs/rate-limits>,
<https://openrouter.ai/docs/api-reference/limits>.

## Ordre retenu

**Groq → Gemini 3.8 Flash → Gemini 3.5 Flash-Lite → OpenRouter.**

Groq passe en premier parce qu'il est le seul à répondre de façon fiable sur une offre
gratuite. Gemini 3.8 Flash écrit mieux et invente moins, mais 20 requêtes par jour ne
tiennent pas une journée d'usage : il devient le premier secours. Les inventions de Groq
sont signalées par « À vérifier avant publication » ; celles sur la devise et les
« nutriments » ont été ajoutées à la vérification après cette comparaison.

Pour remettre Gemini en tête une fois la facturation Google activée, dans `.env` :

```
GEMINI_MODEL=gemini-4-hydrogen
GEMINI_FALLBACK_MODEL=gemini-3.8-flash
LLM_PROVIDER_ORDER=gemini,groq,openrouter
```

# Textes complets

## Groq — openai/gpt-oss-120b

### Brand Brief

1 appel(s) ; 1124 jetons en entrée, 634 en sortie ; 1.9 s.

```text
Éclat Atlas incarne l'élégance marocaine avec une approche naturelle et sensorielle, mettant en avant le rituel de beauté à base d'huile d'argan et de figue de barbarie. Son ton émotionnel crée une connexion intime avec les consommatrices en valorisant l'éclat et le bien‑être.

Consignes de ton :
- Adopter un ton émotionnel, chaleureux et inspirant
- Mettre en avant le caractère authentique et artisanal
- Faire ressentir le plaisir du rituel quotidien

À utiliser : naturel, éclat, rituel, argan, figue de barbarie, hydratation, lumière, légèreté
À éviter : miracle, anti‑âge, chimique

Stratégies :
- Rituels d'éclat : Proposer des contenus qui décrivent le rituel quotidien d'application du sérum, en soulignant les sensations et les bénéfices sensoriels. Sujets : Comment intégrer le Sérum Éclat dans votre routine matinale pour une peau lumineuse ; Le moment détente : un rituel du soir à l'huile d'argan et figue de barbarie ; Astuce : associer le Sérum Éclat à d'autres soins naturels pour maximiser l'hydratation
- Voyage au cœur du Maroc : Mettre en avant l'origine marocaine du produit, le savoir‑faire d'Agadir et les ingrédients locaux, pour renforcer la notoriété et l'authenticité. Sujets : De l'arganier à votre flacon : le parcours de l'huile d'argan ; Rencontre avec les producteurs de figues de barbarie d'Agadir ; Pourquoi le petit‑lot d'Agadir garantit une qualité exceptionnelle
- Conversion émotionnelle : Créer des contenus courts et percutants qui incitent à l'achat en jouant sur l'émotion et le désir d'éclat, avec des appels à l'action clairs. Sujets : Offrez à votre peau l'éclat qu'elle mérite – découvrez le Sérum Éclat en ligne ; Promotion exclusive en parapharmacie : testez la légèreté du sérum dès aujourd'hui ; Témoignage d'une utilisatrice : le plaisir d'un rituel naturel
```

### Post Instagram en français

1 appel(s) ; 2218 jetons en entrée, 854 en sortie ; 2.4 s.

**Variante emotional** — 433 caractères, 20 hashtags

```text
Ce matin, mon rituel d’éclat a transformé ma peau en un instant 🌅

Je me suis réveillée, le soleil filtrait à travers le rideau et j’ai appliqué quelques gouttes du Sérum Éclat. L’huile d’argan et la figue de barbarie ont glissé comme une caresse, laissant une sensation de légèreté non‑grasse. En quelques secondes, ma peau a retrouvé son éclat naturel, prête à affronter la journée. Ce petit moment devient un véritable rituel de bien‑être, un instant où la beauté rencontre la tradition marocaine.

Adopte le rituel

#naturel #éclat #rituel #argan #figuedebarbari #hydratation #lumière #légèreté #maroc #beautenaturelle #soinvisage #parapharmacie #boutiqueenligne #serumeclat #peauilluminée #rituelquotidien #beauteenrêve #soinartisanal #peauhydratée #marocain
```
Vérification des faits : rien à signaler.

**Variante informative** — 484 caractères, 20 hashtags

```text
Découvrez les secrets du Sérum Éclat, votre nouveau rituel quotidien ✨

Le Sérum Éclat combine l’huile d’argan, riche en nutriments, et l’huile de pépins de figue de barbarie, reconnue pour sa légèreté. Formulé en petites séries à Agadir, il hydrate la peau sans laisser de film gras, tout en illuminant le teint. Sa texture légère pénètre rapidement, apportant une hydratation durable. Disponible en flacon de 30 ml, il se vend en ligne et dans les parapharmacies, à 249 MAD. Intégrez-le à votre routine matinale pour un éclat naturel dès le premier jour.

Teste le sérum

#naturel #éclat #rituel #argan #figuedebarbari #hydratation #lumière #légèreté #maroc #soinvisage #parapharmacie #boutiqueenligne #serumeclat #peauilluminée #routinebeauté #ingrédientsnaturels #qualitéartisanale #peauhydratée #soindujour #beautémarocaine
```
À vérifier avant publication : Promesses médicales ou d'efficacité : « teste »

**Variante promotional** — 422 caractères, 20 hashtags

```text
Offrez à votre peau l’éclat qu’elle mérite avec le Sérum Éclat 🌟

Le Sérum Éclat, né du savoir‑faire d’Agadir, marie l’huile d’argan et la figue de barbarie pour hydrater, illuminer et laisser une texture légère, non‑grasse. En flacon de 30 ml, il vous promet un rituel quotidien qui révèle la lumière naturelle de votre teint. Disponible dès maintenant sur notre boutique en ligne et en parapharmacie, à 249 MAD. Faites le choix d’un soin authentique, issu de petites séries artisanales.

Commandez maintenant

#naturel #éclat #rituel #argan #figuedebarbari #hydratation #lumière #légèreté #maroc #beautenaturelle #soinvisage #parapharmacie #boutiqueenligne #serumeclat #peauilluminée #offreexclusive #soinartisanale #peauhydratée #luxeaccessible #beautémarocaine
```
Vérification des faits : rien à signaler.

### Post Instagram en darija

1 appel(s) ; 2236 jetons en entrée, 804 en sortie ; 2.6 s.

**Variante emotional** — 291 caractères, 20 hashtags

```text
من نهار ما جربت سيروم إكلاط، بشرتي كتشعّ نور بحال الفجر 🌅

كنت كنستيقظ كل نهار وأنا حاسة بملل البشرة، حتى لقيت هاد السيروم ديالنا. أول نقطة من الزيت أركان كتدخل بحلاوة، ومن بعد زيت حبة التين كيضيف لمسة ديال النضارة. حسيت بالراحة، خفة، وما بقاتش البشرة لاصقة. كل مرة كنستعمله، كيعطيني لحظة ديال الرّاحة والاهتمام بنفسي، بحال ريتوال صغير ديال الجمال. 🌿

جربيه دابا

#éclat #naturel #rituel #argan #figuedebarbarie #hydratation #lumière #légèreté #maroc #agadir #cosmétiques #beauté #serum #visage #parapharmacie #onlineshop #skincare #beautyroutine #glow #naturalbeauty
```
Vérification des faits : rien à signaler.

**Variante informative** — 324 caractères, 20 hashtags

```text
كيفاش سيروم إكلاط كيعمل على إضاءة البشرة بخطوات بسيطة؟

سيروم إكلاط فيه زيت أركان وزيت حبة التين، مزيج طبيعي كيعطي ترطيب عميق وخفة فالملمس. الزيت أركان معروف بخصائصه المرطبة، وزيت حبة التين غني بفيتامينات كتعزز الإشراق. كل قطرة كتدخل بسرعة بلا ما تخلّي البشرة لاصقة، وتخلي اللون ديال الوجه يولي أكثر وضوح. استعمليه صباحاً قبل الماكياج أو مساءً قبل النوم للحصول على إضاءة طبيعية. 🌸

اكتشف التفاصيل

#éclat #naturel #rituel #argan #figuedebarbarie #hydratation #lumière #légèreté #maroc #agadir #cosmétiques #beauté #serum #visage #parapharmacie #onlineshop #skincare #beautyroutine #glow #naturalingredients
```
À vérifier avant publication : Ingrédients ou composition : « بفيتامينات »

**Variante promotional** — 288 caractères, 20 hashtags

```text
عطي لبشرتك الإشراقة اللي تستاهلها مع سيروم إكلاط الآن! ✨

سيروم إكلاط هو ريتوالك اليومي للضوء والنعومة. تركيبة طبيعية من زيت أركان وزيت حبة التين كترطب بعمق وتمنح البشرة إضاءة فورية بلا زيتية. خفيف، غير لاصق، ومصمم للنساء اللي كيحبّوا الجمال الطبيعي. متوفر الآن في المتجر الإلكتروني وفي الصيدليات. ما تفوتيش الفرصة، خدي خطوة للّوحة ديال الإشراقة!

اشترِ الآن

#éclat #naturel #rituel #argan #figuedebarbarie #hydratation #lumière #légèreté #maroc #agadir #cosmétiques #beauté #serum #visage #parapharmacie #onlineshop #skincare #beautyroutine #glow #shopnow
```
À vérifier avant publication : Lieux de vente et livraison : « الصيدليات »

### Post Instagram en anglais

1 appel(s) ; 2218 jetons en entrée, 1071 en sortie ; 3.1 s.

**Variante emotional** — 509 caractères, 20 hashtags

```text
When the sunrise kisses your skin, the ritual begins 🌅✨

I still remember the first time I drizzled the Sérum Éclat onto my face. The silky touch of argan and fig oil felt like a whisper from the Moroccan desert, turning my morning routine into a moment of pure indulgence. Each drop awakens a gentle glow, a natural radiance that stays with me all day. It's more than skincare – it's a cherished ritual that celebrates light, hydration, and the quiet joy of self‑care.

Feel the elegance of Agadir in every application and let your skin shine with effortless éclat.

Experience the ritual now

#naturel #éclat #rituel #argan #figuedebarbarie #hydratation #lumière #légèreté #maroc #artisanat #beautyroutine #skincareroutine #glowup #selfcare #naturalskincare #parapharmacy #onlineshop #serumeclat #moroccanbeauty #beautyritual
```
Vérification des faits : rien à signaler.

**Variante informative** — 487 caractères, 20 hashtags

```text
Discover why Sérum Éclat is the perfect daily glow booster 🌿

Sérum Éclat combines two powerful Moroccan oils: pure argan and seed oil from the figue de barbarie. This lightweight, non‑greasy formula hydrates the skin while delivering a luminous finish. The 30 ml bottle is crafted in small batches in Agadir, ensuring each drop retains its natural purity. Use a few drops each morning and evening to enjoy lasting hydration, a brighter complexion, and a feather‑light feel that absorbs instantly.

Ideal for all skin types seeking natural radiance.

Shop the serum today

#naturel #éclat #rituel #argan #figuedebarbarie #hydratation #lumière #légèreté #maroc #artisanat #beautyroutine #skincarefacts #glow #naturalskincare #parapharmacy #onlineshop #serumeclat #moroccanbeauty #beautyingredients #skincaretips
```
Vérification des faits : rien à signaler.

**Variante promotional** — 458 caractères, 20 hashtags

```text
Give your skin the luminous touch it craves – Sérum Éclat awaits ✨

Elevate your daily ritual with Sérum Éclat, the natural serum that hydrates, illuminates, and feels weightless. Enriched with argan and figue de barbarie oils, this 30 ml gem delivers a radiant complexion without any greasy residue. Hand‑crafted in Agadir and available online and in parapharmacies, it’s your shortcut to a luminous, refreshed look. At 249 USD, it’s a small indulgence for lasting éclat.

Treat yourself to the light‑kissed glow you deserve.

Buy now and shine

#naturel #éclat #rituel #argan #figuedebarbarie #hydratation #lumière #légèreté #maroc #artisanat #beautyroutine #skincareaddict #glowup #naturalskincare #parapharmacy #onlineshop #serumeclat #moroccanbeauty #beautydeal #luxuryskincare
```
À vérifier avant publication : Promesses médicales ou d'efficacité : « treat »


## Gemini — gemini-3.8-flash

### Brand Brief

Échec : HTTP 429 — Le quota Gemini est dépassé (limite par minute ou quota du jour). Patientez un instant avant de réessayer.

### Post Instagram en français

1 appel(s) ; 2203 jetons en entrée, 1165 en sortie ; 37.0 s.

**Variante emotional** — 513 caractères, 16 hashtags

```text
Prendre un instant pour soi, c’est le plus beau des cadeaux. ✨ Prête à illuminer votre peau ?

Imaginez la douceur d'un rituel né sous le soleil d'Agadir. Quelques gouttes suffisent pour transformer votre routine en une véritable parenthèse de sérénité.

Notre Sérum Éclat allie la générosité de l'huile d'argan et la précieuse huile de pépins de figue de barbarie. Sa texture légère, délicate et non grasse se fond immédiatement pour hydrater et réveiller la lumière naturelle de votre visage.

Conçu avec passion et façonné en petites séries, ce soin invite la pureté de notre terroir dans votre quotidien.

Commandez votre flacon en ligne

#soinnaturel #huiledargan #figuedebarbarie #rituelbeaute #eclatnaturel #agadir #beauteauthentique #cosmetiquenaturelle #serumvisage #soinvisage #slowbeauty #teintlumineux #terroirmarocain #faitmain #bienetre #hydratation
```
Vérification des faits : rien à signaler.

**Variante informative** — 473 caractères, 15 hashtags

```text
Saviez-vous que deux trésors d'Agadir suffisent pour illuminer votre teint au quotidien ? 🌿

Dans notre Sérum Éclat (flacon de 30 ml), nous avons réuni deux ingrédients d'exception : l'huile d'argan et l'huile de pépins de figue de barbarie.

Ce soin naturel est élaboré en petites séries pour préserver toute son authenticité. Sa formule hydrate parfaitement votre peau tout en illuminant votre teint, grâce à une texture légère, douce et non grasse qui pénètre en un instant.

Un geste simple à intégrer matin ou soir pour enrichir votre rituel de beauté habituel.

Découvrez le sérum en parapharmacie et sur notre boutique en ligne

#cosmetiquemarocaine #huiledargan #figuedebarbarie #ingredientsnaturels #serumvisage #eclat #agadir #hydratationnaturelle #soinnaturel #rituelsoin #beautevisage #parapharmacie #petiteseries #soinauthentique #astucebeaute
```
Vérification des faits : rien à signaler.

**Variante promotional** — 482 caractères, 16 hashtags

```text
Envie d'un teint lumineux et frais ? Le Sérum Éclat est là pour réenchanter vos journées ! ✨

Offrez à votre visage un soin naturel d'exception au prix de 249.00. Formulé à Agadir en petites séries, notre Sérum Éclat 30 ml concentre les vertus de l'huile d'argan et de l'huile de pépins de figue de barbarie.

Ce soin hydrate durablement et illumine votre teint sans laisser de fini huileux, grâce à sa texture légère et non grasse.

Ne tardez pas à adopter ce précieux rituel : retrouvez votre flacon sur notre boutique en ligne ou directement en parapharmacies partenaires !

Achetez votre Sérum Éclat dès maintenant

#serumeclat #huiledargan #figuedebarbarie #boutiqueenligne #parapharmacie #soineclat #teintlumineux #rituelnaturel #agadir #soinvisage #beautenaturelle #produitnaturel #offrenaturelle #achatbeaute #cosmetiquevegetale #eclat
```
Vérification des faits : rien à signaler.

### Post Instagram en darija

Échec : HTTP 429 — Le quota Gemini est dépassé (limite par minute ou quota du jour). Patientez un instant avant de réessayer.

### Post Instagram en anglais

Échec : HTTP 429 — Le quota Gemini est dépassé (limite par minute ou quota du jour). Patientez un instant avant de réessayer.


## Gemini — gemini-3.5-flash-lite

### Brand Brief

1 appel(s) ; 1089 jetons en entrée, 529 en sortie ; 3.8 s.

```text
Éclat Atlas incarne une beauté authentique et chaleureuse ancrée au Maroc. Le style est à la fois émotionnel et élégant, mettant en valeur l'art de prendre soin de soi à travers des compositions naturelles.

Consignes de ton :
- Utiliser un ton émotionnel et sensoriel pour évoquer le bien-être
- Valoriser la fabrication artisanale en petites séries à Agadir
- Rester factuel sur les bénéfices des produits sans utiliser de termes médicaux ou promesses exagérées

À utiliser : naturel, éclat, rituel, argan, figue de barbarie, Agadir
À éviter : miracle, anti-âge, chimique, guéri, cliniquement prouvé

Stratégies :
- Immersion sensorielle : Mettre en avant l'expérience du soin et la sensorialité des ingrédients naturels. Sujets : La texture légère et non grasse du Sérum Éclat ; L'origine marocaine des ingrédients ; Créer son rituel beauté quotidien
- Savoir-faire et authenticité : Insister sur la fabrication locale et la production en petites séries. Sujets : La fabrication artisanale à Agadir ; L'histoire de l'huile d'argan et de la figue de barbarie ; Le choix des petites séries pour garantir la qualité
- Découverte produit : Présenter clairement les caractéristiques du Sérum Éclat et ses points de vente. Sujets : Présentation du Sérum Éclat 30 ml ; Où trouver nos produits en ligne et en parapharmacie ; Les bienfaits hydratants du Sérum Éclat
```

### Post Instagram en français

Échec : HTTP 503 — Gemini est momentanément indisponible. Réessayez dans un instant.

### Post Instagram en darija

Échec : HTTP 503 — Gemini est momentanément indisponible. Réessayez dans un instant.

### Post Instagram en anglais

Échec : HTTP 503 — Gemini est momentanément indisponible. Réessayez dans un instant.

