"""Crée le compte et la marque de démonstration (cosmétiques « Éclat Atlas »).

    docker compose exec api python -m scripts.seed_demo

Le script ne fait aucun appel au modèle de langage : il écrit seulement en base un
compte déjà vérifié, une marque, deux audiences et trois produits. Il peut être relancé
sans risque : ce qui existe déjà n'est ni dupliqué ni modifié.

Compte par défaut : demo@marketgen.example / Demo-MarketGen-2026 (modifiable avec
--email et --password). À supprimer avant toute mise en ligne publique.
"""

import argparse
import asyncio

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.modules.auth.models import User
from app.modules.brands import service
from app.modules.brands.models import Brand
from app.modules.brands.schemas import AudienceCreate, BrandCreate, ProductCreate
from scripts.eval_briefs import AUDIENCES, BRAND, PRODUCTS

DEMO_EMAIL = "demo@marketgen.example"
DEMO_PASSWORD = "Demo-MarketGen-2026"


async def seed(email: str, password: str) -> None:
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                email=email,
                password_hash=hash_password(password),
                full_name="Compte de démonstration",
                email_verified=True,
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
            print(f"Compte créé : {email}")
        else:
            print(f"Compte déjà présent : {email} (mot de passe inchangé)")

        brand = await db.scalar(
            select(Brand).where(Brand.owner_id == user.id, Brand.name == BRAND["name"])
        )
        if brand is not None:
            print(f"Marque déjà présente : {brand.name}")
            return

        profile = {
            key: BRAND[key]
            for key in ("name", "sector", "description", "tone", "languages", "objectives")
        }
        brand = await service.create_brand(
            db,
            user.id,
            BrandCreate(
                **profile,
                brand_guidelines={
                    "words_to_use": BRAND["words_to_use"],
                    "words_to_avoid": BRAND["words_to_avoid"],
                },
                audiences=[AudienceCreate(**audience) for audience in AUDIENCES],
            ),
        )
        for product in PRODUCTS:
            await service.create_product(db, brand.id, ProductCreate(**product))
        print(f"Marque créée : {brand.name} ({len(AUDIENCES)} audiences, {len(PRODUCTS)} produits)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--email", default=DEMO_EMAIL)
    parser.add_argument("--password", default=DEMO_PASSWORD, help="8 caractères au minimum")
    args = parser.parse_args()
    if len(args.password) < 8:
        parser.error("le mot de passe doit compter au moins 8 caractères")
    asyncio.run(seed(args.email.strip().lower(), args.password))


if __name__ == "__main__":
    main()
