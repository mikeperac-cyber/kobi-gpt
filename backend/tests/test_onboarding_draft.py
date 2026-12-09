import json

from app.services.llm_service import LLMError

SAID = "Gaziantep'te 2005'ten beri fıstık kavuruyoruz, 25 kişiyiz, ISO 22000 belgemiz var."


async def _new_user(client):
    r = await client.post("/api/auth/register", json={"name": "Ali", "email": "ali@new.com", "password": "password123",
                                                     "kvkk_consent": True})
    assert r.status_code == 201, r.text


async def test_draft_fills_company_and_product_from_the_producers_words(client, fake_llm):
    await _new_user(client)
    fake_llm.responses = [json.dumps({
        "company": {"name": "Bozkurt Gıda", "city": "gaziantep", "sector": "gida", "description_tr": "Fıstık kavurma.",
                    "founded_year": 2005, "employee_count": 25, "certifications": ["iso 22000", "Nobel"],
                    "min_order_note": None},
        "product": {"name_tr": "Kavrulmuş Antep fıstığı", "description_tr": None, "material_or_ingredients": "fıstık",
                    "unit": "kg"}})]
    r = await client.post("/api/onboarding/draft", json={"text": SAID})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["source"] == "llm"
    c = d["draft"]["company"]
    assert c["city"] == "Gaziantep" and c["certifications"] == ["ISO 22000"]  # only real provinces and listed certs
    assert c["founded_year"] == 2005 and c["employee_count"] == 25 and c["sector"] == "gida"
    assert d["draft"]["product"]["name_tr"] == "Kavrulmuş Antep fıstığı"
    assert SAID in fake_llm.prompts[0] and "do not invent" in fake_llm.prompts[0]


async def test_implausible_values_are_dropped(client, fake_llm):
    await _new_user(client)
    fake_llm.responses = [json.dumps({"company": {"city": "Atlantis", "founded_year": 1700, "employee_count": 0},
                                      "product": {}})]
    c = (await client.post("/api/onboarding/draft", json={"text": SAID})).json()["draft"]["company"]
    assert c["city"] is None and c["founded_year"] is None and c["employee_count"] is None


async def test_ai_failure_gives_an_empty_draft_not_an_error(client, fake_llm):
    await _new_user(client)
    fake_llm.responses = [LLMError("down")] * 3
    r = await client.post("/api/onboarding/draft", json={"text": SAID})
    assert r.status_code == 200 and r.json()["source"] == "template"
    assert r.json()["draft"]["company"]["name"] is None


async def test_needs_sign_in_short_text_and_own_photos(client, fake_llm):
    assert (await client.post("/api/onboarding/draft", json={"text": SAID})).status_code == 401
    await _new_user(client)
    assert (await client.post("/api/onboarding/draft", json={"text": "fıstık"})).status_code == 422
    r = await client.post("/api/onboarding/draft", json={"text": SAID, "photos": ["/uploads/products/someone-else.webp"]})
    assert r.status_code in (403, 404, 422) and fake_llm.prompts == []
