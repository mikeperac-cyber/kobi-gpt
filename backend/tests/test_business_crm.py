from datetime import datetime, timezone

import pytest

from app.services.business_service import crm_stage


@pytest.mark.parametrize("status,loyal,stage", [
    ("new", False, "lead"), ("draft_ready", False, "lead"), ("sent", False, "lead"), ("replied", False, "lead"),
    ("quoted", False, "negotiating"), ("won", False, "active"), ("won", True, "loyal"),
    ("lost", False, "closed"), ("do_not_contact", False, "closed")])
def test_stage_mapping(status, loyal, stage):
    assert crm_stage({"status": status, "loyal": loyal}) == stage


def test_stage_lost_overrides_loyal():
    assert crm_stage({"status": "lost", "loyal": True}) == "closed"


async def test_loyal_requires_won(producer, db):
    a = await producer("Aaa")
    lead = (await db.leads.insert_one({"company_id": a["company"]["id"], "company_name": "L", "status": "new",
                                       "country": "DE", "created_at": datetime.now(timezone.utc)})).inserted_id
    c, lid = a["client"], str(lead)
    r = await c.patch(f"/api/leads/{lid}/loyal", json={"loyal": True})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "not_won"
    r = await c.patch(f"/api/leads/{lid}", json={"status": "won", "deal_value": 1000, "deal_currency": "EUR"})
    assert r.status_code == 200, r.text
    r = await c.patch(f"/api/leads/{lid}/loyal", json={"loyal": True})
    assert r.status_code == 200 and r.json()["stage"] == "loyal"


async def test_crm_counts(producer, db):
    a, b = await producer("Aaa"), await producer("Bbb")
    now, cid = datetime.now(timezone.utc), a["company"]["id"]
    base = {"company_id": cid, "company_name": "L", "country": "DE", "created_at": now}
    await db.leads.insert_many([
        {**base, "status": "new"}, {**base, "status": "quoted"},
        {**base, "status": "won", "deal_value": 1000, "deal_currency": "EUR"},
        {**base, "status": "won", "loyal": True, "deal_value": 500, "deal_currency": "EUR"},
        {**base, "status": "lost"}])
    d = (await a["client"].get("/api/business/crm")).json()
    assert [(s["stage"], s["count"]) for s in d["stages"]] == [("lead", 1), ("negotiating", 1), ("active", 1), ("loyal", 1)]
    assert d["closed"] == 1 and d["won_totals"] == [{"currency": "EUR", "amount": 1500.0}]
    d = (await b["client"].get("/api/business/crm")).json()
    assert [s["count"] for s in d["stages"]] == [0, 0, 0, 0] and d["closed"] == 0 and d["won_totals"] == []


async def test_lead_list_has_stage(producer, db):
    a = await producer("Aaa")
    await db.leads.insert_one({"company_id": a["company"]["id"], "company_name": "L", "status": "quoted",
                               "country": "DE", "created_at": datetime.now(timezone.utc)})
    items = (await a["client"].get("/api/leads")).json()
    assert items and all("stage" in i for i in items) and items[0]["stage"] == "negotiating"
