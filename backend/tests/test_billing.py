import json

import pytest
from bson import ObjectId

from app.services import billing_service as bs
from app.services.llm_service import LLMError

LEAD = json.dumps({"company_name": "Müller GmbH", "country": "DE"})


async def _draft(p):
    return await p["client"].post("/api/drafts/lead", json={"text": "Müller GmbH, Hamburg"})


async def _bal(p):
    return (await p["client"].get("/api/billing")).json()


async def test_new_company_starts_with_welcome_credits(producer):
    p = await producer("Ali")
    b = await _bal(p)
    assert b["plan"] == "trial" and b["balance"] == bs.WELCOME_CREDITS and b["unlimited"] is False
    assert b["prices"]["storefront"] == 10 and b["plans"]["start"] == {"credits": 200, "eur": 40}
    assert [h["kind"] for h in b["history"]] == ["welcome"]


async def test_success_costs_credits_failure_costs_nothing(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = [LEAD]
    assert (await _draft(p)).json()["source"] == "llm"
    assert (await _bal(p))["balance"] == bs.WELCOME_CREDITS - 1
    fake_llm.responses = [LLMError("down")] * 3
    assert (await _draft(p)).json()["source"] == "template"
    b = await _bal(p)
    assert b["balance"] == bs.WELCOME_CREDITS - 1
    assert [(h["kind"], h["delta"], h["action"]) for h in b["history"]][0] == ("usage", -1, "form_draft")


async def test_out_of_credits_is_refused_before_the_ai_runs(producer, fake_llm, db):
    p = await producer("Ali")
    await db.companies.update_one({}, {"$set": {"billing.extra_credits": 0}})
    r = await _draft(p)
    assert r.status_code == 402 and r.json()["detail"]["code"] == "no_credits"
    assert fake_llm.prompts == []
    # a background job is refused before it starts, too
    r = await p["client"].post("/api/storefronts/generate", json={"text": "Fıstık"})
    assert r.status_code == 402 and await db.jobs.count_documents({}) == 0


async def test_monthly_allowance_is_used_first_then_extra(producer, fake_llm, db):
    p = await producer("Ali")
    await bs.account(p["company"]["id"])
    await db.companies.update_one({}, {"$set": {"billing.plan": "start", "billing.period": "2000-01",
                                                "billing.plan_credits": 3, "billing.extra_credits": 5}})
    b = await _bal(p)  # a new month: the allowance is refilled, unused plan credits expire, extras stay
    assert b["plan_credits"] == 200 and b["extra_credits"] == 5
    await db.companies.update_one({}, {"$set": {"billing.plan_credits": 0}})
    fake_llm.responses = [LEAD]
    await _draft(p)
    b = await _bal(p)
    assert b["plan_credits"] == 0 and b["extra_credits"] == 4


async def test_house_and_demo_companies_are_never_charged(producer, fake_llm, db):
    p = await producer("Ali")
    await bs.account(p["company"]["id"])
    await db.companies.update_one({}, {"$set": {"billing.plan": "house", "billing.extra_credits": 0}})
    fake_llm.responses = [LEAD]
    assert (await _draft(p)).status_code == 200
    b = await _bal(p)
    assert b["unlimited"] is True and b["balance"] == 0


async def test_request_then_admin_grants(producer, admin_client, db):
    p = await producer("Ali")
    r = await p["client"].post("/api/billing/request", json={"want": "start", "note": "EFT ile"})
    assert r.status_code == 201
    assert (await p["client"].post("/api/billing/request", json={"want": "pack"})).status_code == 409
    assert (await p["client"].get("/api/admin/billing")).status_code == 403
    ov = (await admin_client.get("/api/admin/billing")).json()
    assert [x["want"] for x in ov["requests"]] == ["start"]
    cid = p["company"]["id"]
    assert (await admin_client.put(f"/api/admin/billing/{cid}/plan", json={"plan": "start"})).status_code == 200
    r = await admin_client.post(f"/api/admin/billing/{cid}/grant", json={"credits": 100, "note": "EFT 12.12", "eur": 40})
    assert r.status_code == 200
    b = await _bal(p)
    assert b["plan"] == "start" and b["plan_credits"] == 200 and b["extra_credits"] == bs.WELCOME_CREDITS + 100
    assert b["open_request"] is None
    row = next(x for x in (await admin_client.get("/api/admin/billing")).json()["companies"] if x["id"] == cid)
    assert row["paid_eur"] == 40 and row["plan_eur"] == 40
    assert (await admin_client.post(f"/api/admin/billing/{ObjectId()}/grant", json={"credits": 1, "note": "x"})).status_code == 404


async def test_admin_changes_prices(producer, admin_client, fake_llm):
    r = await admin_client.put("/api/admin/billing/config", json={"prices": {"form_draft": 3}, "plans": {"start": {"credits": 250}}})
    assert r.status_code == 200 and r.json()["prices"]["form_draft"] == 3 and r.json()["plans"]["start"]["eur"] == 40
    assert (await admin_client.put("/api/admin/billing/config", json={"prices": {"made_up": 1}})).status_code == 422
    p = await producer("Ali")
    fake_llm.responses = [LEAD]
    await _draft(p)
    assert (await _bal(p))["balance"] == bs.WELCOME_CREDITS - 3


@pytest.mark.parametrize("plan_credits,extra,expected", [(5, 5, (4, 5)), (0, 5, (0, 4)), (1, 0, (0, 0))])
async def test_spend_buckets(db, producer, plan_credits, extra, expected):
    p = await producer("Ali")
    await bs.account(p["company"]["id"])
    await db.companies.update_one({}, {"$set": {"billing.plan_credits": plan_credits, "billing.extra_credits": extra}})
    company = await db.companies.find_one({})
    await bs.spend(company, "form_draft")
    b = (await db.companies.find_one({}))["billing"]
    assert (b["plan_credits"], b["extra_credits"]) == expected


async def test_billing_says_demo(producer, db):
    from bson import ObjectId
    p = await producer("Ali")
    assert (await p["client"].get("/api/billing")).json()["demo"] is False
    await db.companies.update_one({"_id": ObjectId(p["company"]["id"])}, {"$set": {"is_demo_company": True}})
    assert (await p["client"].get("/api/billing")).json()["demo"] is True
