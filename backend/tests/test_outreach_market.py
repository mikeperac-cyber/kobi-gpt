"""Outreach, quotes and ads: written in the buyer's market language, ready-made text in English where we have none,
and refused until the producer has picked a target market."""
import json

import pytest

from app.core.markets import MARKETS, text_language
from app.services import outreach_service
from app.services.ad_service import CTA_LABELS, ad_facts, fallback_copy
from app.services.llm_service import LLMError
from app.services.outreach_service import FALLBACK, OPT_OUT_LINES
from tests.test_quotes import _rates, body as quote_body, lead as make_lead  # noqa: F401  (_rates: autouse fixture)

FAKE = "0" * 24
FR = {"subject": "Pistaches de Gaziantep", "body": "Bonjour, nous sommes Bozkurt Gida. Nous envoyons volontiers des échantillons."}


async def _market(p, code):
    assert (await p["client"].put("/api/market", json={"country_code": code})).status_code == 200


def test_text_language_falls_back_to_english():
    assert text_language("de", {"de": 1, "en": 1}) == "de"
    assert [text_language(x, {"de": 1, "en": 1}) for x in ("fr", "ja", "en")] == ["en", "en", "en"]


def test_every_market_language_has_an_opt_out_line():
    assert set(MARKETS.values()) | {"tr"} <= set(OPT_OUT_LINES)
    assert len(set(OPT_OUT_LINES.values())) == len(OPT_OUT_LINES)  # no language left as a copy of another


def test_buyer_language_is_gone():
    assert not hasattr(outreach_service, "buyer_language")


# ---- language -------------------------------------------------------------------------------------

async def test_french_lead_gets_a_french_email_with_an_opt_out(producer, fake_llm):
    p = await producer("Ali")
    prompts = []
    fake_llm.responses = lambda pr: prompts.append(pr) or json.dumps(FR if "outreach_first_contact" in pr else {"text": "Merhaba"})
    lid = await make_lead(p, "FR")
    m = (await p["client"].post(f"/api/leads/{lid}/draft", json={})).json()
    assert m["language"] == "fr" and m["body"].startswith("Bonjour") and not m["fallback"]
    assert m["body"].endswith(OPT_OUT_LINES["fr"]) and OPT_OUT_LINES["en"] not in m["body"]  # never mixed-language
    assert "buyer_language: fr" in next(x for x in prompts if "outreach_first_contact" in x)


async def test_ai_down_french_lead_gets_the_english_template_labelled_english(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = [LLMError("down")] * 6
    lid = await make_lead(p, "FR")
    m = (await p["client"].post(f"/api/leads/{lid}/draft", json={})).json()
    assert m["fallback"] and m["language"] == "en" and OPT_OUT_LINES["en"] in m["body"]
    assert FALLBACK["en"]["close"].format(company="Bozkurt Gıda", contact="Hans") in m["body"]


async def test_japanese_lead_quote_and_documents_are_english(producer, fake_llm, db):
    p = await producer("Ali")
    lid = await make_lead(p, "JP")
    r = await p["client"].post("/api/quotes", json=quote_body(p, lid))
    assert r.status_code == 201, r.text
    q = r.json()
    r = await p["client"].post(f"/api/quotes/{q['id']}/approve")
    assert r.status_code == 200, r.text
    for kind, name in (("proforma", "Proforma"), ("packing", "Packing")):
        doc = await p["client"].get(f"/api/quotes/{q['id']}/documents/{kind}")
        assert doc.status_code == 200 and doc.content[:4] == b"%PDF", kind
        assert name.lower() in doc.headers["content-disposition"].lower()


@pytest.mark.parametrize("country,subject", [("AT", "Angebot"), ("FR", "Quotation")])
async def test_handed_off_quote_returns_its_cover_email_in_the_market_language(producer, fake_llm, country, subject):
    p = await producer("Ali")  # no email provider in tests: approving hands the quote off to the producer's mail app
    lid = await make_lead(p, country)
    q = (await p["client"].post("/api/quotes", json=quote_body(p, lid))).json()
    r = (await p["client"].post(f"/api/quotes/{q['id']}/approve")).json()
    assert r["status"] == "handed_off" and r["cover"]["subject"].startswith(subject) and r["cover"]["body"]


def test_ad_fallback_and_cta_for_french_are_english():
    facts = ad_facts({"name": "Bozkurt", "city": "Gaziantep"}, {"name_tr": "Fıstık"}, "FR")
    assert facts["buyer_language"] == "fr"
    assert "Request a quote today" in fallback_copy(facts).variants[0].body
    assert CTA_LABELS.get("fr", CTA_LABELS["en"])["quote"] == "Request a quote"


# ---- no market ------------------------------------------------------------------------------------

@pytest.mark.parametrize("method,path,payload", [
    ("post", "/api/leads/{lead}/draft", {}),
    ("post", "/api/leads/{lead}/followup", None),
    ("post", "/api/leads/{lead}/reply", {"text": "Merci, envoyez le prix."}),
    ("post", "/api/messages/" + FAKE + "/approve", None),
    ("post", "/api/leads/{lead}/pitch", {"product_id": "{product}"}),
    ("post", "/api/quotes", "quote"),
    ("post", "/api/quotes/" + FAKE + "/approve", None),
    ("post", "/api/ads", {"product_id": "{product}", "country": "FR"}),
])
async def test_outreach_quotes_and_ads_refuse_without_a_market(producer, method, path, payload):
    p = await producer("Ali")
    lid = await make_lead(p, "FR")
    await _market(p, None)
    if payload == "quote":
        payload = quote_body(p, lid)
    elif payload:
        payload = {k: v.replace("{product}", p["product"]["id"]) if isinstance(v, str) else v for k, v in payload.items()}
    r = await getattr(p["client"], method)(path.replace("{lead}", lid), json=payload)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "market_unset", (path, r.text)


@pytest.mark.parametrize("country,lang", [("JP", "en"), ("IL", "en"), ("GE", "en"), ("RU", "ru"), ("FR", "fr")])
def test_ad_image_text_is_in_a_language_the_font_can_draw(country, lang):
    assert ad_facts({"name": "Bozkurt"}, {"name_tr": "Fıstık"}, country)["buyer_language"] == lang
