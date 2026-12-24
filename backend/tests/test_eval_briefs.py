"""Jeu d'essai de l'évaluation et de la démonstration : il doit suivre les gabarits de prompts."""

from scripts.eval_briefs import AUDIENCES, BRAND, PRODUCTS

from app.ai.gateway import render_prompt
from app.modules.brands.schemas import AudienceCreate, ProductCreate


def test_brand_brief_prompt_renders_with_the_evaluation_data():
    rendered = str(
        render_prompt(
            "brand_brief.v1.j2", {"brand": BRAND, "audiences": AUDIENCES, "products": PRODUCTS}
        )
    )
    assert "Éclat Atlas" in rendered
    assert "huile d'argan" in rendered
    assert "parapharmacies partenaires" in rendered


def test_evaluation_data_fits_the_api_schemas():
    for product in PRODUCTS:
        assert ProductCreate(**product).ingredients
    for audience in AUDIENCES:
        AudienceCreate(**audience)
