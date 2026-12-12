import json
from asyncio import sleep

from bson import ObjectId

from app.core.ratelimit import reset_all  # noqa: F401
from app.services.llm_service import LLMProviderError

BODY = {"country": "DE", "country_name": "Almanya", "buyer_type": "importer"}


async def wait_job(c, job_id):
    for _ in range(200):
        job = (await c.get(f"/api/jobs/{job_id}")).json()
        if job["status"] != "running":
            return job
        await sleep(0.02)
    raise AssertionError("job did not finish")


def _cand(i, domain, **kw):
    return {"company_name": f"Firma {i}", "website": f"https://{domain}", "domain": domain,
            "source_url": f"https://{domain}/kontakt", "country": "DE", "buyer_type": "importer",
            "fit_reason": "Importiert Nüsse", "evidence": "Nüsse", "verified": True,
            "email": f"info@{domain}", "lead_id": None, **kw}


async def _job(db, p, kind="lead_discovery", status="done"):
    r = await db.jobs.insert_one({"company_id": p["company"]["id"], "kind": kind, "status": status, "steps": [],
                                  "result": {"candidates": [_cand(0, "nuss.de"), _cand(1, "known.de")]}})
    return str(r.inserted_id)


async def test_discover_without_key_job_done(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = ['{"queries": ["pistachio importer Germany"]}']
    r = await p["client"].post("/api/leads/discover", json={**BODY, "product_id": p["product"]["id"]})
    assert r.status_code == 200
    job = await wait_job(p["client"], r.json()["job_id"])
    assert job["status"] == "done" and job["result"]["reason"] == "search_unavailable"


async def test_discover_rate_limited(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = lambda prompt: '{"queries": ["x importer"]}'
    for _ in range(5):
        assert (await p["client"].post("/api/leads/discover", json={**BODY, "product_id": p["product"]["id"]})).status_code == 200
    r = await p["client"].post("/api/leads/discover", json={**BODY, "product_id": p["product"]["id"]})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "rate_limited"


async def test_discover_other_companys_product_404(producer):
    a, b = await producer("Ali"), await producer("Veli")
    r = await a["client"].post("/api/leads/discover", json={**BODY, "product_id": b["product"]["id"]})
    assert r.status_code == 404


async def test_accept_creates_lead_with_source(producer, db):
    p = await producer("Ali")
    jid = await _job(db, p)
    r = await p["client"].post(f"/api/leads/discover/{jid}/accept", json={"indexes": [0]})
    assert r.status_code == 200 and r.json()["skipped"] == [] and len(r.json()["created"]) == 1
    cand = (await db.jobs.find_one({"_id": ObjectId(jid)}))["result"]["candidates"][0]
    lead = await db.leads.find_one({"source": "web_search"})
    assert lead["source_note"] == cand["source_url"][:200] and lead["email"] == cand["email"]
    assert lead["score_breakdown"]["source"] == 10 and lead["website"] == cand["website"]
    assert cand["lead_id"] == str(lead["_id"]) and lead["company_id"] == p["company"]["id"]
    assert lead["verified"] is True


async def test_accept_skips_known_domain_and_repeat(producer, db):
    p = await producer("Ali")
    await db.leads.insert_one({"company_id": p["company"]["id"], "company_name": "K", "email": "x@www.known.de",
                               "status": "do_not_contact", "source": "manual"})
    jid = await _job(db, p)
    r = await p["client"].post(f"/api/leads/discover/{jid}/accept", json={"indexes": [0, 1]})
    assert len(r.json()["created"]) == 1 and r.json()["skipped"] == [{"index": 1, "reason": "duplicate"}]
    r = await p["client"].post(f"/api/leads/discover/{jid}/accept", json={"indexes": [0]})
    assert r.json() == {"created": [], "skipped": [{"index": 0, "reason": "already_added"}]}
    assert await db.leads.count_documents({"source": "web_search"}) == 1


async def test_accept_bad_index_422(producer, db):
    p = await producer("Ali")
    jid = await _job(db, p)
    for idx in ([5], [], [-1]):
        assert (await p["client"].post(f"/api/leads/discover/{jid}/accept", json={"indexes": idx})).status_code == 422


async def test_accept_running_job_409(producer, db):
    p = await producer("Ali")
    jid = await _job(db, p, status="running")
    r = await p["client"].post(f"/api/leads/discover/{jid}/accept", json={"indexes": [0]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "job_not_ready"
    jid = await _job(db, p, kind="compliance")
    assert (await p["client"].post(f"/api/leads/discover/{jid}/accept", json={"indexes": [0]})).status_code == 409


async def test_accept_other_companys_job_404(producer, db):
    a, b = await producer("Ali"), await producer("Veli")
    jid = await _job(db, b)
    assert (await a["client"].post(f"/api/leads/discover/{jid}/accept", json={"indexes": [0]})).status_code == 404


async def test_accept_concurrent_double_click_creates_one_lead(producer, db):
    from asyncio import gather

    p = await producer("Ali")
    jid = await _job(db, p)
    rs = await gather(*[p["client"].post(f"/api/leads/discover/{jid}/accept", json={"indexes": [0]}) for _ in range(4)])
    assert sum(len(r.json()["created"]) for r in rs) == 1
    assert await db.leads.count_documents({"source": "web_search"}) == 1
    lead = await db.leads.find_one({"source": "web_search"})
    assert (await db.jobs.find_one({"_id": ObjectId(jid)}))["result"]["candidates"][0]["lead_id"] == str(lead["_id"])


async def test_accept_stores_phone(producer, db):
    p = await producer("Ali")
    r = await db.jobs.insert_one({"company_id": p["company"]["id"], "kind": "lead_discovery", "status": "done",
                                  "steps": [], "result": {"candidates": [_cand(0, "nuss.de", phone="+49401234567")]}})
    res = await p["client"].post(f"/api/leads/discover/{r.inserted_id}/accept", json={"indexes": [0]})
    lead = (await p["client"].get(f"/api/leads/{res.json()['created'][0]}")).json()
    assert lead["phone"] == "+49401234567"


async def test_accept_stores_fit_without_changing_score(producer, db):
    p = await producer("Ali")
    r = await db.jobs.insert_one({"company_id": p["company"]["id"], "kind": "lead_discovery", "status": "done",
                                  "steps": [], "result": {"candidates": [_cand(0, "a.de", fit=5), _cand(1, "b.de", fit=1)]}})
    res = (await p["client"].post(f"/api/leads/discover/{r.inserted_id}/accept", json={"indexes": [0, 1]})).json()
    a, b = [(await p["client"].get(f"/api/leads/{i}")).json() for i in res["created"]]
    assert (a["fit"], b["fit"]) == (5, 1) and a["score"] == b["score"]


async def test_find_more_uses_previous_job(producer, db, fake_llm, monkeypatch):
    from app.services import lead_search_service as ls
    p = await producer("Ali")
    prev = await db.jobs.insert_one({"company_id": p["company"]["id"], "kind": "lead_discovery", "status": "done",
                                     "steps": [], "result": {"candidates": [], "queries": ["q1"],
                                                             "seen_domains": ["nuss.de"]}})

    async def fs(queries, *, company_id, max_results=10):
        return [{"url": f"https://{d}/", "domain": d, "title": d, "snippet": "", "text": "Import von Nüssen"}
                for d in ("nuss.de", "neu.de")]

    async def fe(urls, *, company_id):
        return {}

    monkeypatch.setattr(ls, "search", fs)
    monkeypatch.setattr(ls, "extract", fe)
    verdict = json.dumps({"candidates": [{"url": "https://neu.de/", "company_name": "Neu GmbH", "is_buyer": True,
                                          "buyer_type": "importer", "fit_reason": "importiert",
                                          "evidence": "Import von Nüssen"}]})
    fake_llm.responses = lambda prompt: json.dumps({"queries": ["q2"]}) if "# lead_queries" in prompt else verdict
    r = await p["client"].post("/api/leads/discover", json={**BODY, "product_id": p["product"]["id"],
                                                             "previous_job_id": str(prev.inserted_id)})
    assert r.status_code == 200, r.text
    job = await wait_job(p["client"], r.json()["job_id"])
    assert [c["domain"] for c in job["result"]["candidates"]] == ["neu.de"]
    assert "q1" in fake_llm.prompts[0]


async def test_find_more_rejects_foreign_and_running_jobs(producer, db):
    a, b = await producer("Ali"), await producer("Veli")
    body = {**BODY, "product_id": a["product"]["id"]}
    foreign = await _job(db, b)
    assert (await a["client"].post("/api/leads/discover", json={**body, "previous_job_id": foreign})).status_code == 404
    running = await _job(db, a, status="running")
    r = await a["client"].post("/api/leads/discover", json={**body, "previous_job_id": running})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "job_not_ready"
    other = await _job(db, a, kind="gtip")
    r = await a["client"].post("/api/leads/discover", json={**body, "previous_job_id": other})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "job_not_ready"


async def test_find_more_refused_for_demo(producer, db):
    p = await producer("Ali")
    await db.companies.update_one({"_id": ObjectId(p["company"]["id"])}, {"$set": {"is_demo_company": True}})
    jid = await _job(db, p)
    r = await p["client"].post("/api/leads/discover", json={**BODY, "product_id": p["product"]["id"],
                                                             "previous_job_id": jid})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "not_for_demo"
