import io
import json

import pytest
from PIL import Image, ImageFont

from app.models.ad import AdCopyOut, AdVariant
from app.services import ad_service

COMPANY = {"name": "Bozkurt Gıda", "city": "Gaziantep", "sector": "gida", "certifications": ["ISO 22000"],
           "founded_year": 1998, "employee_count": 25}
PRODUCT = {"name_tr": "Antep fıstığı", "description_tr": "Kavrulmuş Antep fıstığı", "material_or_ingredients": "fıstık",
           "unit": "kg", "moq": 100}
FACTS = ad_service.ad_facts(COMPANY, PRODUCT, "DE")


def V(**kw):
    base = {"headline": "Pistazien aus Gaziantep", "body": "Geröstet, direkt vom Hersteller.", "body_tr": "Kavrulmuş, üreticiden.",
            "cta": "quote", "hashtags": ["Pistazien"]}
    return AdVariant(**{**base, **kw})


def test_facts_never_include_price():
    f = ad_service.ad_facts(COMPANY, {**PRODUCT, "price_floor": 9.5}, "DE")
    assert "price_floor" not in f and "9.5" not in json.dumps(f) and f["buyer_language"] == "de"


def test_number_check_drops_invented_numbers():
    out = AdCopyOut(variants=[V(headline="ISO 22000 Antep fıstığı"), V(headline="%50 indirim"), V(body="MOQ 500 kg")],
                    audience_note="Einkäufer in 3 Ländern")
    checked = ad_service.check_copy(out, ad_service.ad_facts(COMPANY, {**PRODUCT, "moq": 500.0}, "DE"))
    assert [v.headline for v in checked.variants] == ["ISO 22000 Antep fıstığı", V().headline]
    assert checked.audience_note == ""


def test_hashtags_cleaned():
    checked = ad_service.check_copy(AdCopyOut(variants=[V(hashtags=["#Pistachio", "made in turkey", "Pistachio"])], audience_note=""), FACTS)
    assert checked.variants[0].hashtags == ["Pistachio", "madeinturkey"]


def test_fallback_is_in_buyer_language():
    out = ad_service.fallback_copy(FACTS)
    v = out.variants[0]
    assert v.cta == "quote" and "Türkiye" in v.body and len(v.headline) <= 40 and "Antep fıstığı" in v.body_tr
