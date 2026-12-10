"""Weekly buyer search: producers on paid plans keep a finished search running every Monday."""
from datetime import datetime, timezone

from bson import ObjectId

from app.services.saved_search_service import iso_week


async def _plan(db, p, plan):
    await db.companies.update_one({"_id": ObjectId(p["company"]["id"])}, {"$set": {"billing.plan": plan}})


async def _job(db, p, seen=("a.de",), buyer_type="importer", country="DE", status="done", kind="lead_discovery",
               **result):
    r = await db.jobs.insert_one({
        "company_id": p["company"]["id"], "kind": kind, "status": status, "steps": [],
        "result": {"product_id": p["product"]["id"], "country": country, "country_name": "Almanya",
                   "buyer_type": buyer_type, "seen_domains": list(seen), "queries": ["q"], "candidates": [],
                   **result}})
    return str(r.inserted_id)


async def _save(p, jid):
    return await p["client"].post("/api/saved-searches", json={"job_id": jid})


def test_iso_week_uses_turkish_date():
    assert iso_week(datetime(2026, 12, 13, 22, 0, tzinfo=timezone.utc)) == "2026-W51"  # Monday 01:00 in Turkey
    assert iso_week(datetime(2026, 12, 13, 20, 0, tzinfo=timezone.utc)) == "2026-W50"


async def test_trial_cannot_save_402(db, producer):
    p = await producer("Ali")
    r = await _save(p, await _job(db, p))
    assert r.status_code == 402 and r.json()["detail"]["code"] == "paid_plan_required"


async def test_paid_saves_with_seen_domains(db, producer):
    p = await producer("Ali")
    await _plan(db, p, "start")
    r = await _save(p, await _job(db, p))
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["active"] is True and s["seen_domains"] == ["a.de"] and s["country"] == "DE"
    assert s["product_id"] == p["product"]["id"] and s["buyer_type"] == "importer"


async def test_same_search_reactivates_and_unions(db, producer):
    p = await producer("Ali")
    await _plan(db, p, "start")
    sid = (await _save(p, await _job(db, p))).json()["id"]
    assert (await p["client"].patch(f"/api/saved-searches/{sid}", json={"active": False})).status_code == 200
    r = await _save(p, await _job(db, p, seen=("b.de",)))
    assert r.status_code == 201 and r.json()["id"] == sid
    assert r.json()["active"] is True and r.json()["seen_domains"] == ["a.de", "b.de"]
    assert await db.saved_searches.count_documents({}) == 1


async def test_fourth_active_refused(db, producer):
    p = await producer("Ali")
    await _plan(db, p, "pro")
    ids = [(await _save(p, await _job(db, p, buyer_type=b))).json()["id"]
           for b in ("importer", "distributor", "wholesaler")]
    r = await _save(p, await _job(db, p, buyer_type="retailer"))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "saved_search_limit"
    await p["client"].patch(f"/api/saved-searches/{ids[0]}", json={"active": False})
    assert (await _save(p, await _job(db, p, buyer_type="retailer"))).status_code == 201
    r = await p["client"].patch(f"/api/saved-searches/{ids[0]}", json={"active": True})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "saved_search_limit"


async def test_downgrade_pauses_not_deletes(db, producer):
    p = await producer("Ali")
    await _plan(db, p, "start")
    sid = (await _save(p, await _job(db, p))).json()["id"]
    await _plan(db, p, "trial")
    rows = (await p["client"].get("/api/saved-searches")).json()
    assert len(rows) == 1 and rows[0]["paused"] is True and rows[0]["active"] is True
    assert rows[0]["product_name"]
    await p["client"].patch(f"/api/saved-searches/{sid}", json={"active": False})
    r = await p["client"].patch(f"/api/saved-searches/{sid}", json={"active": True})
    assert r.status_code == 402 and r.json()["detail"]["code"] == "paid_plan_required"


async def test_demo_refused(db, producer):
    p = await producer("Ali")
    await db.companies.update_one({"_id": ObjectId(p["company"]["id"])}, {"$set": {"is_demo_company": True}})
    r = await _save(p, await _job(db, p))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "not_for_demo"


async def test_job_must_be_done_discovery(db, producer):
    p = await producer("Ali")
    await _plan(db, p, "start")
    for jid in (await _job(db, p, status="running"), await _job(db, p, kind="gtip"),
                await _job(db, p, product_id=None)):
        r = await _save(p, jid)
        assert r.status_code == 409 and r.json()["detail"]["code"] == "job_not_ready"


async def test_list_only_own(db, producer):
    a, b = await producer("Ali"), await producer("Veli")
    await _plan(db, a, "start")
    await _save(a, await _job(db, a))
    assert (await b["client"].get("/api/saved-searches")).json() == []
