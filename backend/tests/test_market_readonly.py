"""No market: compliance refuses to run; read-only places show the unset state, never Germany."""
from bson import ObjectId

from app.services.business_service import fallback_profile
from app.services.llm_service import LLMError
from app.services.scoring import lead_score
from tests.test_business_profile import wait_job


async def _no_market(p):
    assert (await p["client"].put("/api/market", json={"country_code": None})).status_code == 200


async def test_compliance_check_refuses_without_a_market_and_charges_nothing(producer, db):
    p = await producer("Ali")
    await _no_market(p)
    before = (await db.companies.find_one({"_id": ObjectId(p["company"]["id"])})).get("billing")
    r = await p["client"].post("/api/compliance/check", json={"product_id": p["product"]["id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "market_unset"
    assert await db.jobs.count_documents({}) == 0
    assert (await db.companies.find_one({"_id": ObjectId(p["company"]["id"])})).get("billing") == before


async def test_dashboard_shows_no_market(producer):
    p = await producer("Ali")
    await _no_market(p)
    assert (await p["client"].get("/api/dashboard")).json()["company"]["country_code"] is None


def test_scoring_without_a_market_gives_no_country_points():
    lead = {"source": "manual", "country": "DE", "email": "", "notes": ""}
    assert lead_score(lead, [], None)["breakdown"]["country"] == 0
    assert lead_score(lead, [], "DE")["breakdown"]["country"] == 15


async def test_scored_lead_without_a_market_is_not_scored_for_germany(producer):
    p = await producer("Ali")
    await _no_market(p)
    r = await p["client"].post("/api/leads", json={"company_name": "Müller GmbH", "country": "DE", "contact_name": "Hans",
                                                   "source_note": "fair"})
    assert r.status_code == 201 and r.json()["score_breakdown"]["country"] == 0


def test_profile_fallback_without_a_market_names_no_country():
    icp = fallback_profile({"name": "Bozkurt"}, [], None, "tr")["icp"][0]
    assert icp["countries"] == [] and "None" not in icp["name"] and "DE" not in icp["name"]


async def test_profile_draft_without_a_market_never_says_germany(producer, fake_llm):
    p = await producer("Ali")
    await _no_market(p)
    fake_llm.responses = [LLMError("x")] * 3
    job = await wait_job(p["client"], (await p["client"].post("/api/business/profile/draft")).json()["job_id"])
    assert job["status"] == "done" and job["result"]["draft"]["icp"][0]["countries"] == []
