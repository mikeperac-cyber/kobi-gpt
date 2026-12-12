"""The Monday run: GitHub Actions calls the internal route; each call runs one due weekly search."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from bson import ObjectId

from app.core.config import get_settings
from app.services import lead_search_service as ls
from app.services import outreach_service
from app.services.billing_service import month
from app.services.saved_search_service import iso_week

URL = "/api/internal/weekly-search"
HDR = {"X-Cron-Secret": "s3cret"}


@pytest.fixture
def secret(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    get_settings.cache_clear()


@pytest.fixture
def web(monkeypatch):
    """Search returns the domains in web.domains; every page shows its own labelled phone and imports nuts."""
    class Web:
        domains = ["a.de", "b.de"]
        calls = 0
    w = Web()

    async def fs(queries, *, company_id, max_results=10):
        w.calls += 1
        return [{"url": f"https://{d}/", "domain": d, "title": d, "snippet": "",
                 "text": f"Import von Nüssen. info@{d} Tel: +49 40 123456{7 + i}"} for i, d in enumerate(w.domains)]

    async def fe(urls, *, company_id):
        return {}

    monkeypatch.setattr(ls, "search", fs)
    monkeypatch.setattr(ls, "extract", fe)
    return w


@pytest.fixture
def judge(fake_llm):
    def answer(prompt):
        if "# lead_queries" in prompt:
            return json.dumps({"queries": ["nuss importeur"]})
        urls = [u for u in ("https://a.de/", "https://b.de/", "https://c.de/") if u in prompt]
        return json.dumps({"candidates": [{"url": u, "company_name": u[8:12], "is_buyer": True, "buyer_type": "importer",
                                           "fit_reason": "imports nuts", "evidence": "Import von Nüssen", "fit": 4}
                                          for u in urls]})
    fake_llm.responses = answer
    return fake_llm


class FakeMail:
    name = "fake"

    def __init__(self):
        self.sent = []

    async def send(self, to, subject, body, **kw):
        self.sent.append({"to": to, "subject": subject, "body": body, **kw})
        return "id"


async def _paid(db, p, plan="start", **billing):
    b = {"plan": plan, "period": month(), "plan_credits": 200, "extra_credits": 0, **billing}  # a full block, as account() keeps it
    await db.companies.update_one({"_id": ObjectId(p["company"]["id"])}, {"$set": {"billing": b}})


async def _saved(db, p, seen=(), **over):
    doc = {"company_id": p["company"]["id"], "product_id": p["product"]["id"], "country": "DE",
           "country_name": "Almanya", "buyer_type": "importer", "active": True,
           "created_at": datetime.now(timezone.utc), "last_run_at": None, "last_run_week": None,
           "last_job_id": None, "last_result": None, "last_found": 0, "seen_domains": list(seen), **over}
    return (await db.saved_searches.insert_one(doc)).inserted_id


async def test_route_hidden_without_secret(client):
    assert (await client.post(URL, headers=HDR)).status_code == 404


async def test_route_rejects_wrong_secret(client, secret):
    assert (await client.post(URL, headers={"X-Cron-Secret": "nope"})).status_code == 403
    assert (await client.post(URL)).status_code == 403


async def test_runs_one_search_per_call(client, db, producer, secret, web, judge):
    p = await producer("Ali")
    await _paid(db, p)
    await _saved(db, p)
    await _saved(db, p, buyer_type="distributor")
    r1 = (await client.post(URL, headers=HDR)).json()
    assert r1["ran"] and r1["remaining"] == 1
    r2 = (await client.post(URL, headers=HDR)).json()
    assert r2["ran"] and r2["ran"] != r1["ran"] and r2["remaining"] == 0
    assert (await client.post(URL, headers=HDR)).json() == {"ran": None, "remaining": 0}


async def test_same_week_not_rerun(client, db, producer, secret, web, judge):
    p = await producer("Ali")
    await _paid(db, p)
    await _saved(db, p)
    await client.post(URL, headers=HDR)
    assert (await client.post(URL, headers=HDR)).json()["ran"] is None
    assert web.calls == 1


async def test_stale_running_marked_error_not_rerun(client, db, producer, secret, web, judge):
    p = await producer("Ali")
    await _paid(db, p)
    now = datetime.now(timezone.utc)
    sid = await _saved(db, p, last_result="running", last_run_week=iso_week(now),
                       last_run_at=now - timedelta(minutes=20))
    assert (await client.post(URL, headers=HDR)).json() == {"ran": None, "remaining": 0}
    assert (await db.saved_searches.find_one({"_id": sid}))["last_result"] == "error"
    assert web.calls == 0


async def test_due_skips_unpaid_and_demo(client, db, producer, secret, web, judge):
    trial, demo = await producer("Ali"), await producer("Veli")
    await _saved(db, trial)
    await _paid(db, demo)
    await db.companies.update_one({"_id": ObjectId(demo["company"]["id"])}, {"$set": {"is_demo_company": True}})
    await _saved(db, demo)
    assert (await client.post(URL, headers=HDR)).json() == {"ran": None, "remaining": 0}
    assert web.calls == 0


async def test_no_credits_recorded_not_charged(client, db, producer, secret, web, judge):
    p = await producer("Ali")
    await _paid(db, p, period=month(), plan_credits=0, extra_credits=0)
    sid = await _saved(db, p)
    assert (await client.post(URL, headers=HDR)).json()["ran"] == str(sid)
    s = await db.saved_searches.find_one({"_id": sid})
    assert s["last_result"] == "no_credits" and s["last_job_id"] is None
    assert await db.jobs.count_documents({}) == 0 and web.calls == 0


async def test_nothing_new_is_free(client, db, producer, secret, web, judge):
    p = await producer("Ali")
    await _paid(db, p)
    sid = await _saved(db, p, seen=("a.de", "b.de"))
    await client.post(URL, headers=HDR)
    s = await db.saved_searches.find_one({"_id": sid})
    assert s["last_result"] == "nothing_new" and s["last_found"] == 0
    assert not await db.credit_ledger.count_documents({"kind": "usage"})


async def test_found_records_and_charges(client, db, producer, secret, web, judge):
    p = await producer("Ali")
    await _paid(db, p)
    sid = await _saved(db, p, seen=("old.de",))
    await client.post(URL, headers=HDR)
    s = await db.saved_searches.find_one({"_id": sid})
    assert s["last_result"] == "found" and s["last_found"] == 2
    assert s["seen_domains"] == ["a.de", "b.de", "old.de"] and s["last_run_week"] == iso_week(datetime.now(timezone.utc))
    job = await db.jobs.find_one({"_id": ObjectId(s["last_job_id"])})
    assert job["status"] == "done" and job["company_id"] == p["company"]["id"]
    assert job["result"]["candidates"][0]["phone"] == "+49401234567"
    usage = await db.credit_ledger.find({"kind": "usage"}).to_list(5)
    assert [(u["action"], u["delta"]) for u in usage] == [("lead_search", -5)]


async def test_digest_sent_once_to_owner(client, db, producer, secret, web, judge, monkeypatch):
    mail = FakeMail()
    monkeypatch.setattr(outreach_service, "get_email_provider", lambda: mail)
    p = await producer("Ali")
    await _paid(db, p)
    await _saved(db, p)
    await client.post(URL, headers=HDR)
    assert len(mail.sent) == 1
    m = mail.sent[0]
    assert m["to"] == "ali@firma.com" and "2" in m["body"] and "?find=" in m["body"]
    await client.post(URL, headers=HDR)
    assert len(mail.sent) == 1


async def test_no_digest_when_nothing_verified(client, db, producer, secret, web, fake_llm, monkeypatch):
    mail = FakeMail()
    monkeypatch.setattr(outreach_service, "get_email_provider", lambda: mail)
    fake_llm.responses = lambda prompt: json.dumps({"queries": ["q"]}) if "# lead_queries" in prompt \
        else json.dumps({"candidates": []})
    p = await producer("Ali")
    await _paid(db, p)
    sid = await _saved(db, p)
    await client.post(URL, headers=HDR)
    s = await db.saved_searches.find_one({"_id": sid})
    assert s["last_result"] == "nothing_new" and s["last_found"] == 0 and mail.sent == []


async def test_no_provider_no_error(client, db, producer, secret, web, judge):
    p = await producer("Ali")
    await _paid(db, p)
    await _saved(db, p)
    assert (await client.post(URL, headers=HDR)).status_code == 200


async def test_last_call_recorded_for_admin(client, admin_client, db, secret):
    assert (await admin_client.get("/api/admin/stats")).json()["weekly_search"] == {"last_call_at": None}
    await client.post(URL, headers=HDR)
    assert (await admin_client.get("/api/admin/stats")).json()["weekly_search"]["last_call_at"]


async def test_two_calls_at_once_run_the_search_once(producer, db, secret, web, judge, monkeypatch):
    """A second call read the search as due, but the first already claimed it this week: no second run or charge."""
    from app.services import saved_search_service as sss
    p = await producer("Ali")
    await _paid(db, p)
    sid = await _saved(db, p)
    stale = await sss._due(db, iso_week(datetime.now(timezone.utc)))  # what the second call saw
    await db.saved_searches.update_one({"_id": sid}, {"$set": {"last_run_week": iso_week(datetime.now(timezone.utc)),
                                                               "last_result": "running"}})
    monkeypatch.setattr(sss, "_due", lambda db, week: _ret(stale))
    r = (await p["client"].post(URL, headers=HDR)).json()
    assert r["ran"] is None and web.calls == 0
    assert await db.credit_ledger.count_documents({"kind": "usage"}) == 0


async def _ret(x):
    return x


async def test_due_skips_a_company_without_a_market(client, db, producer, secret, web, judge):
    p = await producer("Ali")
    await _paid(db, p)
    sid = await _saved(db, p)
    await db.markets.delete_many({"company_id": p["company"]["id"]})
    assert (await client.post(URL, headers=HDR)).json() == {"ran": None, "remaining": 0}
    assert web.calls == 0
    assert (await db.companies.find_one({"_id": ObjectId(p["company"]["id"])}))["billing"]["plan_credits"] == 200
    assert (await db.saved_searches.find_one({"_id": sid}))["last_run_week"] is None  # runs once a market is set
