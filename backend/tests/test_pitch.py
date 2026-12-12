import pytest

from app.services import storage_service as ss
from app.services.llm_service import LLMProviderError
from app.services.pdf_service import pitch_pdf
from app.services.pitch_service import fallback_pitch

GOOD = '{"headline": "Premium Antep pistachios", "points": ["Harvested in Gaziantep", "BRC certified"], "why_you": "Fits your dried-fruit range."}'


@pytest.fixture(autouse=True)
def _storage(tmp_path):
    ss.set_root(tmp_path)
    yield
    ss.set_root(None)


async def mk_lead(p, **over):
    r = await p["client"].post("/api/leads", json={"company_name": "Müller GmbH", "country": "DE",
                                                    "source_note": "fair", **over})
    return r.json()["id"]


async def pitch(p, lid, pid=None):
    return await p["client"].post(f"/api/leads/{lid}/pitch", json={"product_id": pid or p["product"]["id"]})


async def test_pitch_pdf_created(producer, fake_llm, db):
    p = await producer("Ali")
    lid = await mk_lead(p)
    fake_llm.responses = [GOOD]
    r = await pitch(p, lid)
    assert r.status_code == 200 and not r.json()["fallback"]
    assert (await ss.get_storage().read(r.json()["pitch_pdf_url"])).startswith(b"%PDF")
    from bson import ObjectId
    lead = await db.leads.find_one({"_id": ObjectId(lid)})
    assert lead["pitch_pdf_url"] == r.json()["pitch_pdf_url"] and lead["pitch_product_id"] == p["product"]["id"]
    assert lead["pitch_fallback"] is False


async def test_pitch_with_price_falls_back(producer, fake_llm):
    p = await producer("Ali")
    lid = await mk_lead(p)
    fake_llm.responses = [GOOD.replace("BRC certified", "Only 12 EUR/kg")]
    r = await pitch(p, lid)
    assert r.status_code == 200 and r.json()["fallback"] is True


async def test_pitch_llm_failure_falls_back(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = [LLMProviderError("down")] * 3
    r = await pitch(p, await mk_lead(p))
    assert r.status_code == 200 and r.json()["fallback"] is True


async def test_pitch_never_sees_price_floor(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = [GOOD]
    await pitch(p, await mk_lead(p))
    assert fake_llm.prompts and all("9.5" not in s and "price_floor" not in s for s in fake_llm.prompts)


async def test_pitch_dnc_409(producer, fake_llm, db):
    p = await producer("Ali")
    lid = await mk_lead(p)
    await db.leads.update_one({}, {"$set": {"status": "do_not_contact"}})
    r = await pitch(p, lid)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "do_not_contact"


async def test_pitch_other_companys_product_404(producer, fake_llm):
    a, b = await producer("Ali"), await producer("Veli")
    r = await pitch(a, await mk_lead(a), b["product"]["id"])
    assert r.status_code == 404


def test_fallback_pitch_uses_templates():
    out = fallback_pitch({"country": "DE"}, {"city": "Gaziantep", "certifications": ["BRC"]},
                         {"name_tr": "Fıstık", "moq": 500, "unit": "kg"}, "de")
    assert out["headline"] == "Fıstık" and len(out["points"]) == 1 and out["why_you"] == ""
    assert "Gaziantep" in out["points"][0]  # MOQ and certifications are printed by the PDF, not repeated here


def test_pitch_pdf_without_photo_or_storefront():
    out = pitch_pdf({"headline": "H", "points": ["a", "b"], "why_you": ""}, {"name": "X", "city": "Y"},
                    {"name": "P"}, photo=None, storefront_url=None, lang="en")
    assert out.startswith(b"%PDF")


def test_pitch_pdf_tall_photo_does_not_overflow():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (100, 400), "red").save(buf, format="PNG")
    out = pitch_pdf({"headline": "H", "points": ["a"], "why_you": ""}, {"name": "X"}, {"name": "P"},
                    photo=buf.getvalue(), storefront_url="https://x.example.com", lang="en")
    assert out.startswith(b"%PDF")


@pytest.mark.parametrize("country,lang", [("JP", "en"), ("AE", "en"), ("FR", "fr")])
async def test_pitch_is_written_in_a_language_the_pdf_font_can_draw(producer, fake_llm, country, lang):
    p = await producer("Ali")
    fake_llm.responses = [GOOD]
    await pitch(p, await mk_lead(p, country=country))
    assert any(f"buyer_language: {lang}\n" in s for s in fake_llm.prompts)
