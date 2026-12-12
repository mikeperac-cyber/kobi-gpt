"""The buyer finder needs a target market, and writes its search queries in that market's language."""
import json

from bson import ObjectId

from app.models.lead import DiscoverIn
from app.services import agent_steps
from app.services.lead_discovery_service import STEPS, discover
from tests.test_lead_discovery import patch_search, setup


async def _unset(db, p):
    await db.markets.delete_many({"company_id": p["company"]["id"]})


def _body(p, country="FR"):
    return {"product_id": p["product"]["id"], "country": country, "country_name": "France", "buyer_type": "importer"}


async def test_market_starts_unset_and_can_be_set_changed_and_cleared(producer, db):
    p = await producer("Ali")
    c = p["client"]
    await _unset(db, p)
    assert (await c.get("/api/market")).json() == {"country_code": None}
    r = await c.put("/api/market", json={"country_code": "fr"})
    assert r.status_code == 200 and r.json() == {"country_code": "FR"}
    assert (await db.markets.find_one({"company_id": p["company"]["id"]}))["languages"] == ["fr", "en"]
    await c.put("/api/market", json={"country_code": "US"})
    rows = await db.markets.find({"company_id": p["company"]["id"]}).to_list(None)
    assert len(rows) == 1 and rows[0]["country_code"] == "US" and rows[0]["languages"] == ["en"]
    assert (await c.put("/api/market", json={"country_code": None})).json() == {"country_code": None}
    assert await db.markets.count_documents({"company_id": p["company"]["id"]}) == 0


async def test_market_rejects_unknown_codes(producer):
    c = (await producer("Ali"))["client"]
    for bad in ("XX", "Global", "DEU"):
        assert (await c.put("/api/market", json={"country_code": bad})).status_code == 422


async def test_market_is_per_company(producer, db):
    a, b = await producer("Ali"), await producer("Veli")
    await a["client"].put("/api/market", json={"country_code": "JP"})
    assert (await b["client"].get("/api/market")).json() == {"country_code": "DE"}  # from b's onboarding


async def test_finder_refuses_without_a_market_and_charges_nothing(producer, db):
    p = await producer("Ali")
    await _unset(db, p)
    before = (await db.companies.find_one({"_id": ObjectId(p["company"]["id"])})).get("billing")
    r = await p["client"].post("/api/leads/discover", json=_body(p))
    assert r.status_code == 409
    assert r.json()["detail"] == {"code": "market_unset", "message_key": "errors.market_unset"}
    assert await db.jobs.count_documents({}) == 0
    assert (await db.companies.find_one({"_id": ObjectId(p["company"]["id"])})).get("billing") == before


async def test_finder_rejects_a_country_outside_the_market_list(producer):
    p = await producer("Ali")
    r = await p["client"].post("/api/leads/discover", json=_body(p, country="XX"))
    assert r.status_code == 422


async def test_queries_are_written_in_the_market_language(db, fake_llm, monkeypatch):
    prompts = []

    def answer(prompt):
        prompts.append(prompt)
        return json.dumps({"queries": ["q"]}) if "# lead_queries" in prompt else json.dumps({"candidates": []})
    fake_llm.responses = answer
    patch_search(monkeypatch, [])
    _, company, product = await setup(db)
    for country, lang in (("BE", "fr"), ("JP", "ja"), ("US", "en")):
        prompts.clear()
        job_id = await agent_steps.create_job(db, str(company["_id"]), "lead_discovery", STEPS)
        await discover(job_id, company, product, DiscoverIn(product_id="p", country=country, country_name=country,
                                                             buyer_type="importer"), "tr")
        q = next(x for x in prompts if "# lead_queries" in x)
        assert f"query_language: {lang}\n" in q
