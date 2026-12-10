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


FONTS = ad_service.FONTS
VARIANT = V(headline="Geröstete Pistazien aus Gaziantep", body="Direkt vom Hersteller. ISO 22000 zertifiziert, Mindestmenge 100 kg.").model_dump()


def _photo() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), (200, 120, 40)).save(buf, "PNG")
    return buf.getvalue()


@pytest.mark.parametrize("fmt", ["square", "story", "landscape"])
def test_render_sizes(fmt):
    png = ad_service.render_ad(VARIANT, fmt, _photo(), "Bozkurt Gıda", "de")
    assert Image.open(io.BytesIO(png)).size == ad_service.FORMATS[fmt]


def test_render_without_photo():
    assert Image.open(io.BytesIO(ad_service.render_ad(VARIANT, "square", None, "Bozkurt Gıda", "tr"))).format == "PNG"


def test_render_ignores_a_broken_photo():
    assert Image.open(io.BytesIO(ad_service.render_ad(VARIANT, "square", b"not an image", "Bozkurt Gıda", "en"))).format == "PNG"


def test_wrap_keeps_words_and_width():
    font = ImageFont.truetype(str(FONTS / "NotoSans-Bold.ttf"), 64)
    lines = ad_service.wrap("Geröstete Pistazien aus Gaziantep ĞÜŞİ", font, 900, 3)
    assert all(font.getlength(line) <= 900 for line in lines) and " ".join(lines).startswith("Geröstete Pistazien")


def test_wrap_marks_cut_text():
    font = ImageFont.truetype(str(FONTS / "NotoSans-Regular.ttf"), 40)
    lines = ad_service.wrap("kelime " * 80, font, 500, 2)
    assert len(lines) == 2 and lines[-1].endswith("…") and font.getlength(lines[-1]) <= 500


@pytest.mark.parametrize("fmt", ["square", "story", "landscape"])
def test_long_text_never_runs_into_the_footer(fmt):
    long = V(headline="Geröstete Pistazien aus Gaziantep ĞÜŞ", body=("Direkt vom Hersteller " * 6).strip()).model_dump()
    lay = ad_service.layout(long, fmt)
    assert lay["content_bottom"] <= lay["footer_top"]


def test_prices_and_discounts_dropped_even_when_the_number_is_a_fact():
    facts = ad_service.ad_facts({**COMPANY, "employee_count": 50}, PRODUCT, "DE")
    out = AdCopyOut(variants=[V(headline="50% Rabatt"), V(body="Ab 50 € pro kg"), V(hashtags=["Sale50", "Pistazien", "Black2027Friday"])],
                    audience_note="")
    checked = ad_service.check_copy(out, facts)
    assert len(checked.variants) == 1 and checked.variants[0].hashtags == ["Pistazien"]


def test_large_moq_is_a_plain_number():
    assert ad_service.ad_facts(COMPANY, {**PRODUCT, "moq": 1000000.0}, "DE")["moq"] == "1000000"
    assert ad_service.ad_facts(COMPANY, {**PRODUCT, "moq": 2.5}, "DE")["moq"] == "2.5"


@pytest.mark.parametrize("fmt", ["story", "landscape"])
def test_text_shrinks_rather_than_cutting(fmt):
    long = V(headline="Edelstahlbefestigungselemente DIN", body=("Präzise Schrauben und Muttern aus Bursa " * 4)[:150].strip()).model_dump()
    lay = ad_service.layout(long, fmt)
    assert not any(line.endswith("…") for line in lay["head"] + lay["body"]), (lay["hs"], lay["head"], lay["body"])
