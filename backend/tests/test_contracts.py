import json

import pytest
from bson import ObjectId

from app.services import storage_service as ss
from app.services.llm_service import LLMError
from tests.helpers import load_kb_json
from tests.test_ads import wait_job
from tests.test_quotes import lead, make


@pytest.fixture(autouse=True)
async def _rates(db, tmp_path):
    ss.set_root(tmp_path)
    await db.logistics_rates.insert_many(load_kb_json("logistics_rates"))
    yield
    ss.set_root(None)


async def _create(p, **body):
    r = await p["client"].post("/api/contracts", json=body)
    assert r.status_code == 200, r.text
    job = await wait_job(p["client"], r.json()["job_id"])
    assert job["status"] == "done", job
    return job["result"]["contract"]


async def _sent_quote(p, db, lid, **over):
    q = (await make(p, lid, **over)).json()
    await db.quotes.update_one({"_id": ObjectId(q["id"])}, {"$set": {"status": "sent"}})
    return q["id"]


def failing(c):
    return [(x["code"], x["field"]) for x in c["checks"] if not x["ok"]]


async def test_nda_without_notes_is_free_and_ready(producer, fake_llm):
    p = await producer("Ali")
    c = await _create(p, kind="nda", lead_id=await lead(p))
    assert c["source"] == "records" and c["status"] == "draft" and failing(c) == [] and c["langs"] == ["tr", "de"]
    assert c["template_reviewed"] is False and fake_llm.prompts == []
    assert (await p["client"].get("/api/billing")).json()["balance"] == 60
    r = await p["client"].get(f"/api/contracts/{c['id']}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"


async def test_sales_contract_needs_sent_quote_409(producer, db):
    p = await producer("Ali")
    lid = await lead(p)
    draft = (await make(p, lid)).json()
    r = await p["client"].post("/api/contracts", json={"kind": "sales_contract", "lead_id": lid, "quote_id": draft["id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "quote_not_approved"
    r = await p["client"].post("/api/contracts", json={"kind": "sales_contract", "lead_id": lid})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "quote_not_approved"


async def test_do_not_contact_lead_409(producer, db):
    p = await producer("Ali")
    lid = await lead(p)
    await db.leads.update_one({"_id": ObjectId(lid)}, {"$set": {"status": "do_not_contact"}})
    r = await p["client"].post("/api/contracts", json={"kind": "nda", "lead_id": lid})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "do_not_contact"


async def test_notes_charge_two_and_fill_terms(producer, fake_llm, db):
    p = await producer("Ali")
    lid = await lead(p)
    qid = await _sent_quote(p, db, lid)
    fake_llm.responses = [json.dumps({"payment_terms": "advance_30_70", "incoterm": "FOB", "incoterm_place": "Mersin", "delivery_weeks": 8})]
    c = await _create(p, kind="sales_contract", lead_id=lid, quote_id=qid, notes="%30 peşin, FOB Mersin, 6 haftada teslim")
    f = c["fields"]
    assert c["source"] == "llm" and f["payment_terms"] == "advance_30_70" and f["incoterm"] == "FOB" and f["incoterm_place"] == "Mersin"
    assert f["delivery_weeks"] is None and ("required", "delivery_weeks") in failing(c)  # 8 is not in the notes
    assert f["freight"] > 0 and f["total"] == round(6000.0 + f["freight"], 2) and "price_floor" not in json.dumps(c) and "9.5" not in fake_llm.prompts[0]
    assert (await p["client"].get("/api/billing")).json()["balance"] == 58


async def test_llm_failure_is_free_and_keeps_records(producer, fake_llm, db):
    p = await producer("Ali")
    lid = await lead(p)
    fake_llm.responses = [LLMError("down")] * 3
    c = await _create(p, kind="nda", lead_id=lid, notes="3 yıl süreli")
    assert c["source"] == "records" and c["fields"]["term_years"] == 2
    assert (await p["client"].get("/api/billing")).json()["balance"] == 60


async def test_pdf_blocked_until_checks_pass(producer, db):
    p = await producer("Ali")
    lid = await lead(p)
    c = await _create(p, kind="sales_contract", lead_id=lid, quote_id=await _sent_quote(p, db, lid))
    assert ("required", "hs_code") in failing(c)
    r = await p["client"].get(f"/api/contracts/{c['id']}/pdf")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "checks_failed"
    r = await p["client"].patch(f"/api/contracts/{c['id']}", json={"fields": {"hs_code": "080251", "incoterm_place": "Mersin", "delivery_weeks": 6,
                                                                          "not_a_field": "x"}})
    assert r.status_code == 200 and failing(r.json()) == [] and "not_a_field" not in r.json()["fields"]
    assert (await p["client"].get(f"/api/contracts/{c['id']}/pdf")).status_code == 200


async def test_final_locks_edits(producer):
    p = await producer("Ali")
    c = await _create(p, kind="nda", lead_id=await lead(p))
    r = await p["client"].post(f"/api/contracts/{c['id']}/final")
    assert r.status_code == 200 and r.json()["status"] == "final"
    r = await p["client"].patch(f"/api/contracts/{c['id']}", json={"fields": {"term_years": 3}})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "contract_final"
    assert (await p["client"].get(f"/api/contracts/{c['id']}")).json()["fields"]["term_years"] == 2


async def test_final_needs_checks(producer, db):
    p = await producer("Ali")
    c = await _create(p, kind="nda", lead_id=await lead(p))
    await p["client"].patch(f"/api/contracts/{c['id']}", json={"fields": {"term_years": 40}})
    r = await p["client"].post(f"/api/contracts/{c['id']}/final")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "checks_failed"


async def test_other_company_contract_404(producer):
    a, b = await producer("Aaa"), await producer("Bbb")
    c = await _create(a, kind="nda", lead_id=await lead(a))
    assert (await b["client"].get(f"/api/contracts/{c['id']}")).status_code == 404
    assert (await b["client"].post("/api/contracts", json={"kind": "nda", "lead_id": c["lead_id"]})).status_code == 404


async def test_list_by_lead_and_delete(producer):
    p = await producer("Ali")
    lid = await lead(p)
    c = await _create(p, kind="nda", lead_id=lid)
    assert [x["id"] for x in (await p["client"].get(f"/api/contracts?lead_id={lid}")).json()] == [c["id"]]
    assert (await p["client"].delete(f"/api/contracts/{c['id']}")).status_code == 204
    assert (await p["client"].get(f"/api/contracts?lead_id={lid}")).json() == []


def test_delete_account_removes_contracts():
    from app.routers.account import EXPORT
    from app.services.company_data import COMPANY_COLLECTIONS
    from app.services.demo_service import ACTIVITY
    assert "contracts" in EXPORT and "contracts" in COMPANY_COLLECTIONS and "contracts" in ACTIVITY


async def test_final_contract_stays_downloadable_after_quote_expires(producer, db):
    p = await producer("Ali")
    lid = await lead(p)
    qid = await _sent_quote(p, db, lid)
    c = await _create(p, kind="sales_contract", lead_id=lid, quote_id=qid)
    r = await p["client"].patch(f"/api/contracts/{c['id']}", json={"fields": {"hs_code": "080251", "incoterm_place": "Hamburg", "delivery_weeks": 6}})
    assert failing(r.json()) == [], r.json()
    assert (await p["client"].post(f"/api/contracts/{c['id']}/final")).status_code == 200
    await db.quotes.update_one({"_id": ObjectId(qid)}, {"$set": {"valid_until": "2000-01-01"}})
    await db.leads.update_one({"_id": ObjectId(lid)}, {"$set": {"company_name": "Renamed"}})
    assert failing((await p["client"].get(f"/api/contracts/{c['id']}")).json()) == []
    assert (await p["client"].get(f"/api/contracts/{c['id']}/pdf")).status_code == 200


@pytest.mark.parametrize("fields", [{"contract_date": "10.12.2026"}, {"term_years": "inf"}, {"term_years": 0}, {"term_years": 2.5},
                                    {"term_years": True}, {"buyer_name": ["x"]}])
async def test_patch_rejects_bad_values(producer, fields):
    p = await producer("Ali")
    c = await _create(p, kind="nda", lead_id=await lead(p))
    r = await p["client"].patch(f"/api/contracts/{c['id']}", json={"fields": fields})
    assert r.status_code == 422, r.text


async def test_patch_stores_whole_numbers_as_ints(producer):
    p = await producer("Ali")
    c = await _create(p, kind="nda", lead_id=await lead(p))
    r = await p["client"].patch(f"/api/contracts/{c['id']}", json={"fields": {"term_years": 3.0}})
    assert r.status_code == 200 and r.json()["fields"]["term_years"] == 3


async def test_fr_buyer_gets_english(producer):
    p = await producer("Ali")
    c = await _create(p, kind="nda", lead_id=await lead(p, country="FR"))
    assert c["langs"] == ["tr", "en"]
