import asyncio
import json
from datetime import datetime, timedelta, timezone

from app.models.business import PulseOut
from app.services import agent_steps
from app.services.business_service import check_narrative, compute_pulse_metrics, fallback_pulse
from app.services.llm_service import LLMError
from tests.test_business_profile import wait_job

NOW = datetime.now(timezone.utc)
VALID = json.dumps({"headline": "İyi hafta", "highlights": [], "actions": []})


def ago(days):
    return NOW - timedelta(days=days)


async def test_metrics_windows(producer, db):
    p = await producer("Ali")
    cid = p["company"]["id"]
    base = await compute_pulse_metrics(db, cid, NOW)
    assert base["products_total"] == 1 and base["products_missing_cost"] == 1
    lead = lambda d, **kw: {"company_id": cid, "status": "new", "source": "manual", "created_at": ago(d), **kw}
    await db.leads.insert_many([lead(1), lead(1), lead(10), lead(2, source="rfq")])
    await db.messages.insert_one({"company_id": cid, "direction": "outbound", "status": "sent", "approved_at": ago(3)})
    await db.quotes.insert_one({"company_id": cid, "status": "draft", "created_at": ago(1)})
    await db.products.insert_one({"company_id": cid, "name_tr": "B", "unit_cost": 8, "list_price": 9})
    m = await compute_pulse_metrics(db, cid, NOW)
    assert m["new_leads_7d"] - base["new_leads_7d"] == 3 and m["new_leads_prev_7d"] - base["new_leads_prev_7d"] == 1
    assert m["rfqs_7d"] - base["rfqs_7d"] == 1 and m["messages_sent_7d"] - base["messages_sent_7d"] == 1
    assert m["pending_approvals"] - base["pending_approvals"] == 1
    assert (m["products_total"], m["products_missing_cost"], m["products_low_margin"]) == (2, 1, 1)
    assert m["stage_lead"] - base["stage_lead"] == 4 and all(isinstance(v, int) for v in m.values())


def test_narrative_drops_unbacked_numbers():
    out = PulseOut.model_validate({
        "headline": "Hafta 8 oldu",
        "highlights": [{"metric": "new_leads_7d", "text": "Bu hafta 3 yeni müşteri adayı"},
                       {"metric": "new_leads_7d", "text": "Satışlar %40 arttı"}, {"metric": "made_up", "text": "x"}],
        "actions": [{"text": "Onayla", "link": "https://evil.example"}, {"text": "2 onay bekliyor", "link": "/approvals"},
                    {"text": "Ürünleri 9 kez gözden geçir", "link": "/products"}]})
    r = check_narrative(out, {"new_leads_7d": 3, "pending_approvals": 2})
    assert r.headline == ""
    assert [h.text for h in r.highlights] == ["Bu hafta 3 yeni müşteri adayı"]
    assert [a.link for a in r.actions] == ["/approvals"]


def test_narrative_keeps_window_length():
    out = PulseOut.model_validate({"headline": "Son 7 günde 3 yeni alıcı", "highlights": [], "actions": []})
    assert check_narrative(out, {"new_leads_7d": 3}).headline == "Son 7 günde 3 yeni alıcı"


async def test_pulse_job_emptied_narrative_uses_template(producer, fake_llm):
    c = (await producer("Ali"))["client"]
    fake_llm.responses = [json.dumps({"headline": "Hafta 99 oldu", "highlights": [], "actions": []})]
    job = await wait_job(c, (await c.post("/api/business/pulse")).json()["job_id"])
    p = job["result"]["pulse"]
    assert job["status"] == "done" and p["source"] == "template" and p["narrative"]["headline"]


def test_fallback_pulse_tr_en():
    m = dict.fromkeys(["stage_lead", "new_leads_7d", "won_7d", "products_missing_cost"], 0) | {"pending_approvals": 2}
    tr, en = fallback_pulse(m, "tr"), fallback_pulse(m, "en")
    for r in (tr, en):
        assert [h.metric for h in r.highlights] == ["pending_approvals"]
        assert [a.link for a in r.actions] == ["/approvals", "/leads"]
    assert tr.headline != en.headline and tr.highlights[0].text != en.highlights[0].text


async def test_pulse_job_llm_and_get(producer, fake_llm):
    c = (await producer("Ali"))["client"]
    assert (await c.get("/api/business/pulse")).json() == {"pulse": None, "stale": True, "cash": None}
    fake_llm.responses = [VALID]
    job = await wait_job(c, (await c.post("/api/business/pulse")).json()["job_id"])
    assert job["status"] == "done" and job["result"]["pulse"]["source"] == "llm"
    d = (await c.get("/api/business/pulse")).json()
    assert d["stale"] is False and d["pulse"]["source"] == "llm" and d["pulse"]["narrative"]["headline"] == "İyi hafta"


async def test_pulse_job_fallback(producer, fake_llm):
    c = (await producer("Ali"))["client"]
    fake_llm.responses = [LLMError("x")] * 3
    job = await wait_job(c, (await c.post("/api/business/pulse")).json()["job_id"])
    assert job["status"] == "done" and job["result"]["pulse"]["source"] == "template"
    assert (await c.get("/api/business/pulse")).json()["pulse"]["source"] == "template"


async def test_pulse_stale_after_7_days(producer, db):
    p = await producer("Ali")
    await db.business_pulses.insert_one({"company_id": p["company"]["id"], "week": "x", "metrics": {}, "narrative": {},
                                         "source": "template", "ui_language": "tr", "created_at": ago(8)})
    assert (await p["client"].get("/api/business/pulse")).json()["stale"] is True


async def test_pulse_rate_limited(producer, fake_llm):
    c = (await producer("Ali"))["client"]
    fake_llm.responses = lambda prompt: VALID
    codes = [(await c.post("/api/business/pulse")).status_code for _ in range(11)]
    assert codes[:10] == [200] * 10 and codes[10] == 429
    await asyncio.gather(*agent_steps._tasks)


async def test_pulse_prompt_has_no_private_prices(producer, fake_llm):
    c = (await producer("Ali"))["client"]
    fake_llm.responses = [VALID]
    await wait_job(c, (await c.post("/api/business/pulse")).json()["job_id"])
    assert fake_llm.prompts and not any(k in fake_llm.prompts[0] for k in ("unit_cost", "list_price", "price_floor"))
