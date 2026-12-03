import json
from asyncio import sleep

from app.services.business_service import profile_context
from app.services.llm_service import LLMError
from tests.conftest import onboarding_payload
from tests.helpers import assert_no_floor

VALID = {"brand_voice": "Samimi", "icp": [{"name": "DE importers", "countries": ["DE"], "buyer_type": "importer",
                                           "needs": ""}], "value_propositions": ["ISO 22000 certified production"],
         "competitive_advantages": []}


async def wait_job(c, job_id):
    for _ in range(200):
        job = (await c.get(f"/api/jobs/{job_id}")).json()
        if job["status"] != "running":
            return job
        await sleep(0.02)
    raise AssertionError("job did not finish")


async def test_get_profile_defaults(producer):
    p = await producer("Ali")
    d = (await p["client"].get("/api/business/profile")).json()
    assert d["exists"] is False and d["icp"] == [] and d["version"] == 1


async def test_put_and_get_profile(producer):
    p = await producer("Ali")
    body = {"brand_voice": "Samimi", "icp": [{"name": "DE ithalatçı", "countries": ["de"], "buyer_type": "importer"}],
            "value_propositions": ["ISO 22000"], "competitive_advantages": []}
    assert (await p["client"].put("/api/business/profile", json=body)).status_code == 200
    d = (await p["client"].get("/api/business/profile")).json()
    assert d["exists"] is True and d["icp"][0]["countries"] == ["DE"]


async def test_put_profile_validates(producer):
    c = (await producer("Ali"))["client"]
    assert (await c.put("/api/business/profile", json={"value_propositions": ["x"] * 6})).status_code == 422
    seg = {"name": "n", "countries": ["DE"], "buyer_type": "x"}
    assert (await c.put("/api/business/profile", json={"icp": [seg]})).status_code == 422


async def test_put_company_keeps_profile(producer):
    c = (await producer("Ali"))["client"]
    await c.put("/api/business/profile", json={"brand_voice": "Samimi"})
    assert (await c.put("/api/company", json=onboarding_payload()["company"])).status_code == 200
    assert (await c.get("/api/business/profile")).json()["exists"] is True
    name = (await c.get("/api/company")).json()["name"]
    await c.put("/api/business/profile", json={"brand_voice": "Resmi"})
    assert (await c.get("/api/company")).json()["name"] == name


def test_profile_context_has_no_private_prices():
    prod = {"name_tr": "A", "unit": "kg", "moq": 1, "price_floor": 9, "unit_cost": 5, "list_price": 12}
    assert_no_floor(profile_context({"name": "F", "price_floor": 1}, [prod], "tr"))


async def test_draft_llm(producer, db, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = [json.dumps(VALID)]
    job = await wait_job(p["client"], (await p["client"].post("/api/business/profile/draft")).json()["job_id"])
    assert job["status"] == "done" and job["result"]["source"] == "llm"
    assert job["result"]["draft"]["icp"][0]["countries"] == ["DE"]
    assert "profile" not in await db.companies.find_one({})  # a draft is never saved


async def test_draft_fallback(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = [LLMError("x")] * 3
    job = await wait_job(p["client"], (await p["client"].post("/api/business/profile/draft")).json()["job_id"])
    r = job["result"]
    assert r["source"] == "template" and r["draft"]["icp"][0]["countries"] == ["DE"]
    assert "ISO 22000 sertifikalı üretim" in r["draft"]["value_propositions"]
