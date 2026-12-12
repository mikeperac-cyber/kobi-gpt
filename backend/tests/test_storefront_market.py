"""The storefront is written in the target market's language plus English; it needs a market to be (re)made."""
import json

from bson import ObjectId

from app.models.storefront import MarketAdaptation, SiteConfig
from app.services.storefront_service import fallback_site_config
from tests.helpers import publishable_site_config
from tests.test_storefront_generation import _fixture, _generate

CO = {"name": "Bozkurt Gıda", "city": "Gaziantep", "sector": "gida"}
PRODUCTS = [{"id": "p1", "name_tr": "Antep Fıstığı"}]


def _llm(p, prompts, local=True):
    """Answers the four storefront prompts; records them. local=False: the model leaves `local` null (English market)."""
    def respond(prompt):
        prompts.append(prompt)
        if prompt.startswith("# sf_product_analysis"):
            return json.dumps({"attributes": ["x"], "selling_points": [], "quality_signals": [], "buyer_types": []})
        if prompt.startswith("# sf_market_adaptation"):
            return json.dumps({"key_messages_local": ["m"], "avoid": []})
        if prompt.startswith("# sf_content"):
            cfg = _fixture(p)
            cfg["local"]["hero"]["headline"] = "Pistaches LLM"
            return json.dumps({**cfg, "local": cfg["local"] if local else None})
        return json.dumps({"content": {"headline": "Nouveau", "subheadline": None, "cta": "x"}})
    return respond


async def _market(p, code):
    assert (await p["client"].put("/api/market", json={"country_code": code})).status_code == 200


# ---- reading old storefronts --------------------------------------------------------------------

def test_a_stored_german_storefront_is_read_as_the_local_slot():
    data = publishable_site_config()
    legacy = {**{k: v for k, v in data.items() if k not in ("local", "local_lang")}, "de": data["local"]}
    cfg = SiteConfig.model_validate(legacy)
    assert cfg.local_lang == "de" and cfg.local.products[0].name == "Pistazien"
    dumped = cfg.model_dump()
    assert "de" not in dumped and dumped["local_lang"] == "de"


def test_old_adaptation_key_is_accepted():
    assert MarketAdaptation.model_validate({"key_messages_de": ["a"]}).key_messages_local == ["a"]


# ---- ready-made text when the AI is down ---------------------------------------------------------

def test_fallback_has_local_text_only_where_a_template_exists():
    de = fallback_site_config(CO, PRODUCTS, "b2b", "tr", local_lang="de")
    assert de.local_lang == "de" and de.local.rfq.title and de.en.rfq.title
    for lang in ("fr", None):  # no French template; English market: English only, never German
        cfg = fallback_site_config(CO, PRODUCTS, "b2b", "tr", local_lang=lang)
        assert cfg.local is None and cfg.local_lang is None and cfg.en.rfq.title
        assert not [b for b in cfg.blockers if b.startswith("de.")]


# ---- no market ------------------------------------------------------------------------------------

async def test_generate_refuses_without_a_market_and_charges_nothing(producer, db):
    p = await producer("Ali")
    await _market(p, None)
    before = (await db.companies.find_one({"_id": ObjectId(p["company"]["id"])})).get("billing")
    r = await p["client"].post("/api/storefronts/generate", json={"text": "", "positioning": "b2b", "incoterms": []})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "market_unset"
    assert await db.jobs.count_documents({}) == 0
    assert (await db.companies.find_one({"_id": ObjectId(p["company"]["id"])})).get("billing") == before


async def test_regenerate_and_publish_refuse_without_a_market(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = _llm(p, [])
    await _generate(p)
    await _market(p, None)
    c = p["client"]
    r = await c.post("/api/storefronts/mine/regenerate-section", json={"section": "hero", "lang": "local"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "market_unset"
    assert (await c.post("/api/storefronts/mine/publish")).json()["detail"]["code"] == "market_unset"


async def test_a_published_storefront_stays_live_without_a_market(producer, db, client):
    p = await producer("Ali")
    await db.storefronts.insert_one({"company_id": p["company"]["id"], "country": "DE", "slug": "alt", "status": "published",
                                     "template": "natural", "site_config": publishable_site_config()})
    await _market(p, None)
    r = await client.get("/api/public/storefronts/alt")
    assert r.status_code == 200
    sc = r.json()["site_config"]
    assert sc["local_lang"] == "de" and sc["local"]["products"][0]["name"] == "Pistazien" and sc["en"]
    rfq = {"company_name": "Müller GmbH", "contact_name": "Hans", "email": "hans@mueller.de", "country": "DE",
           "products": [], "quantity": "", "message": "Angebot", "gdpr_consent": True, "website_hp": ""}
    assert (await client.post("/api/public/storefronts/alt/rfq", json=rfq)).status_code == 201  # buyers are never turned away


# ---- the market decides the language -------------------------------------------------------------

async def test_french_market_writes_french_and_english(producer, fake_llm, db):
    p = await producer("Ali")
    await _market(p, "FR")
    prompts = []
    fake_llm.responses = _llm(p, prompts)
    assert (await _generate(p))["status"] == "done"
    for name in ("sf_product_analysis", "sf_market_adaptation", "sf_content"):
        prompt = next(x for x in prompts if x.startswith(f"# {name}"))
        assert "local_lang: fr\n" in prompt and "market: FR\n" in prompt, name
        assert "German" not in prompt.split("ui_language:")[0], name
    sf = (await p["client"].get("/api/storefronts/mine")).json()
    assert sf["country"] == "FR" and sf["needs_regen"] is False
    cfg = sf["site_config"]
    assert cfg["local_lang"] == "fr" and cfg["local"]["hero"]["headline"] == "Pistaches LLM"
    assert cfg["en"]["hero"]["cta"] == "Request a quote"


async def test_english_market_has_english_only(producer, fake_llm):
    p = await producer("Ali")
    await _market(p, "US")
    prompts = []
    fake_llm.responses = _llm(p, prompts, local=False)
    await _generate(p)
    content = next(x for x in prompts if x.startswith("# sf_content"))
    assert "local_lang: none\n" in content
    cfg = (await p["client"].get("/api/storefronts/mine")).json()["site_config"]
    assert cfg["local"] is None and cfg["local_lang"] is None and cfg["en"]["hero"]["headline"]
    r = await p["client"].post("/api/storefronts/mine/regenerate-section", json={"section": "hero", "lang": "local"})
    assert r.status_code == 422  # there is no local text to rewrite


async def test_regenerating_one_section_uses_the_market_language(producer, fake_llm):
    p = await producer("Ali")
    await _market(p, "FR")
    prompts = []
    fake_llm.responses = _llm(p, prompts)
    await _generate(p)
    r = await p["client"].post("/api/storefronts/mine/regenerate-section", json={"section": "hero", "lang": "local"})
    assert r.status_code == 200 and r.json()["section"]["headline"] == "Nouveau"
    regen = next(x for x in prompts if x.startswith("# sf_regen_section"))
    assert 'in the language "fr"' in regen and "German" not in regen.split("ui_language:")[0]


async def test_changing_the_market_keeps_the_page_until_it_is_regenerated(producer, fake_llm, client, db):
    p = await producer("Ali")
    fake_llm.responses = _llm(p, [])
    await _generate(p)
    c = p["client"]
    first = (await c.get("/api/storefronts/mine")).json()
    assert first["needs_regen"] is False and first["site_config"]["local_lang"] == "de"
    await db.storefronts.update_one({"slug": first["slug"]}, {"$set": {"status": "published"}})  # fallback names block publish
    await _market(p, "FR")
    moved = (await c.get("/api/storefronts/mine")).json()
    assert moved["needs_regen"] is True and moved["market"] == "FR"
    live = (await client.get(f"/api/public/storefronts/{first['slug']}")).json()["site_config"]
    assert live["local_lang"] == "de"  # the buyer still sees the German page
    await _generate(p)
    again = (await c.get("/api/storefronts/mine")).json()
    assert again["id"] == first["id"] and again["slug"] == first["slug"] and again["status"] == "published"
    assert again["country"] == "FR" and again["site_config"]["local_lang"] == "fr" and again["needs_regen"] is False


async def test_share_page_defaults_to_the_local_language(producer, db, client):
    p = await producer("Ali")
    data = publishable_site_config()
    data["local"]["seo"]["title"], data["en"]["seo"]["title"] = "Pistazien aus Gaziantep", "Pistachios from Gaziantep"
    await db.storefronts.insert_one({"company_id": p["company"]["id"], "country": "DE", "slug": "s1", "status": "published",
                                     "template": "natural", "site_config": data})
    page = (await client.get("/api/public/storefronts/s1/share")).text
    assert "Pistazien aus Gaziantep" in page and 'content="de_DE"' in page
    page = (await client.get("/api/public/storefronts/s1/share?lang=en")).text
    assert "Pistachios from Gaziantep" in page and 'content="en_GB"' in page
