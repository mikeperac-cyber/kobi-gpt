import json
from datetime import datetime, timedelta, timezone

from bson import ObjectId

from app.services.followup_service import followup_due, followup_subject
from app.services.llm_service import LLMError
from app.services.outreach_service import FALLBACK, OPT_OUT_LINES
from tests.test_outreach import _lead

NOW = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
LEAD = {"status": "sent"}


def _m(days, kind="cold", status="sent", **over):
    at = NOW - timedelta(days=days)
    return {"_id": ObjectId(), "direction": "outbound", "kind": kind, "status": status,
            "subject": "Anfrage zu Pistazien", "approved_at": at, "created_at": at, **over}


async def _sent(db, p, lead_id, days, kind="cold"):
    """An email the producer approved `days` ago, as approve_and_send stores it (mail-app hand-off)."""
    at = datetime.now(timezone.utc) - timedelta(days=days)
    await db.messages.insert_one({
        "lead_id": lead_id, "company_id": p["company"]["id"], "direction": "outbound", "kind": kind,
        "language": "de", "subject": "Anfrage zu Pistazien", "body": "Guten Tag", "body_tr": "Merhaba",
        "translation_language": "tr", "translation_fallback": False, "status": "sent", "approved_by": "u",
        "approved_at": at, "delivery_channel": "mailto", "reject_reason": None, "fallback": False, "created_at": at})


def test_first_followup_due_after_4_days():
    m = _m(4)
    assert followup_due(LEAD, [m], NOW) == {"step": 1, "since": m["approved_at"], "message_id": str(m["_id"])}
    assert followup_due(LEAD, [_m(3.9)], NOW) is None


def test_second_followup_6_days_after_the_first():
    assert followup_due(LEAD, [_m(9), _m(5.9, "followup")], NOW) is None
    assert followup_due(LEAD, [_m(10), _m(6, "followup")], NOW)["step"] == 2


def test_never_more_than_two():
    assert followup_due(LEAD, [_m(30), _m(20, "followup"), _m(10, "followup")], NOW) is None


def test_rfq_answer_waits_for_the_quote_not_a_followup():
    # the answer to a storefront request promised details: the next step is the producer's quote
    assert followup_due(LEAD, [_m(10, "rfq_answer")], NOW) is None
    assert followup_due(LEAD, [_m(20), _m(10, "rfq_answer")], NOW) is None


def test_undated_message_never_breaks_or_triggers():
    assert followup_due(LEAD, [_m(10, approved_at=None, created_at=None)], NOW) is None
    reply = {"direction": "inbound", "kind": "reply", "status": "received"}  # no date: may be newer
    assert followup_due(LEAD, [_m(5), reply], NOW) is None


def test_reply_open_draft_or_status_stop_followups():
    reply = {"direction": "inbound", "kind": "reply", "status": "received", "created_at": NOW - timedelta(days=1)}
    assert followup_due(LEAD, [_m(5), reply], NOW) is None
    for st in ("draft", "sending"):
        assert followup_due(LEAD, [_m(5), _m(0, status=st)], NOW) is None
    for s in ("new", "draft_ready", "replied", "quoted", "won", "lost", "do_not_contact"):
        assert followup_due({"status": s}, [_m(5)], NOW) is None
    assert followup_due(LEAD, [], NOW) is None


def test_naive_datetimes_are_utc():
    m = _m(5)
    m["approved_at"] = m["approved_at"].replace(tzinfo=None)
    assert followup_due(LEAD, [m], NOW)["step"] == 1


def test_missing_approved_at_uses_created_at():
    assert followup_due(LEAD, [_m(5, approved_at=None)], NOW)["step"] == 1


async def test_due_shows_in_leads_and_dashboard(db, producer):
    p = await producer("Ali")
    due = await _lead(db, p, status="sent")
    await _sent(db, p, due, days=5)
    fresh = await _lead(db, p, email="b@x.de", status="sent")
    await _sent(db, p, fresh, days=1)
    by_id = {x["id"]: x["followup_due"] for x in (await p["client"].get("/api/leads")).json()}
    assert by_id[due]["step"] == 1 and by_id[fresh] is None
    assert (await p["client"].get(f"/api/leads/{due}")).json()["followup_due"]["step"] == 1
    assert (await p["client"].get("/api/dashboard")).json()["leads"]["followups_due"] == 1


def _llm(body="Guten Tag, ich melde mich noch einmal kurz.", tr="Merhaba"):
    return lambda prompt: json.dumps({"body": body} if "outreach_followup" in prompt else {"text": tr})


async def _due_lead(db, p, **over):
    lid = await _lead(db, p, status="sent", **over)
    await _sent(db, p, lid, days=5)
    return lid


async def _balance(p):
    return (await p["client"].get("/api/billing")).json()["balance"]


async def test_followup_draft_goes_to_approval_queue(db, producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = _llm()
    lid = await _due_lead(db, p)
    before = await _balance(p)
    r = await p["client"].post(f"/api/leads/{lid}/followup")
    assert r.status_code == 201, r.text
    m = r.json()
    assert (m["kind"], m["followup_step"], m["status"], m["language"]) == ("followup", 1, "draft", "de")
    assert m["subject"] == "AW: Anfrage zu Pistazien" and OPT_OUT_LINES["de"] in m["body"]
    assert m["body_tr"] == "Merhaba" and not m["fallback"]
    assert await _balance(p) == before - 1
    assert (await db.leads.find_one({"_id": ObjectId(lid)}))["status"] == "sent"
    assert m["id"] in [x["id"] for x in (await p["client"].get("/api/approvals")).json()["messages"]]


async def test_second_click_is_not_due(db, producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = _llm()
    lid = await _due_lead(db, p)
    before = await _balance(p)
    assert (await p["client"].post(f"/api/leads/{lid}/followup")).status_code == 201
    r = await p["client"].post(f"/api/leads/{lid}/followup")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "not_due"
    assert await db.messages.count_documents({"lead_id": lid, "kind": "followup"}) == 1
    assert await _balance(p) == before - 1


async def test_not_due_and_do_not_contact_refused(db, producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = _llm()
    early = await _lead(db, p, status="sent")
    await _sent(db, p, early, days=2)
    r = await p["client"].post(f"/api/leads/{early}/followup")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "not_due"
    blocked = await _due_lead(db, p, email="b@x.de")
    await db.leads.update_one({"_id": ObjectId(blocked)}, {"$set": {"status": "do_not_contact"}})
    r = await p["client"].post(f"/api/leads/{blocked}/followup")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "do_not_contact"
    assert not fake_llm.prompts


async def test_llm_failure_uses_free_template(db, producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = [LLMError("x")] * 24
    before = await _balance(p)
    first = (await p["client"].post(f"/api/leads/{await _due_lead(db, p)}/followup")).json()
    assert first["fallback"] is True and first["followup_step"] == 1
    assert FALLBACK["de"]["followup_1"] in first["body"] and OPT_OUT_LINES["de"] in first["body"]
    assert "Guten Tag K W," in first["body"] and first["body_tr"] is None
    second_lead = await _lead(db, p, email="b@x.de", status="sent")
    await _sent(db, p, second_lead, days=12)
    await _sent(db, p, second_lead, days=6, kind="followup")
    second = (await p["client"].post(f"/api/leads/{second_lead}/followup")).json()
    assert second["followup_step"] == 2 and FALLBACK["de"]["followup_2"] in second["body"]
    assert await _balance(p) == before


async def test_price_in_llm_body_falls_back(db, producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = _llm(body="Unser Preis: 12 EUR pro kg")
    m = (await p["client"].post(f"/api/leads/{await _due_lead(db, p)}/followup")).json()
    assert m["fallback"] is True and "EUR" not in m["body"] and FALLBACK["de"]["followup_1"] in m["body"]


async def test_english_outside_dach(db, producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = _llm(body="Hello, I am following up on my last message.")
    m = (await p["client"].post(f"/api/leads/{await _due_lead(db, p, country='US')}/followup")).json()
    assert m["language"] == "en" and m["subject"] == "Re: Anfrage zu Pistazien" and OPT_OUT_LINES["en"] in m["body"]


async def test_followup_prompts_exclude_floor(db, producer, fake_llm):
    p = await producer("Ali")  # onboarding floor is 9.5
    fake_llm.responses = _llm()
    assert (await p["client"].post(f"/api/leads/{await _due_lead(db, p)}/followup")).status_code == 201
    assert fake_llm.prompts
    for pr in fake_llm.prompts:
        assert "price_floor" not in pr and "9.5" not in pr and "9,5" not in pr


def test_reply_prefix_not_doubled():
    assert followup_subject("Anfrage", "de") == "AW: Anfrage"
    assert followup_subject("Enquiry", "en") == "Re: Enquiry"
    assert followup_subject("AW: Anfrage", "de") == "AW: Anfrage"
    assert followup_subject("Re: Anfrage", "de") == "Re: Anfrage"
    assert followup_subject("re: Enquiry", "en") == "re: Enquiry"


async def _followup_draft(db, p, fake_llm, **over):
    fake_llm.responses = _llm()
    lid = await _due_lead(db, p, **over)
    r = await p["client"].post(f"/api/leads/{lid}/followup")
    assert r.status_code == 201, r.text
    return lid, r.json()["id"]


async def test_approving_a_followup_sends_it_and_keeps_lead_status(db, producer, fake_llm):
    p = await producer("Ali")
    lid, mid = await _followup_draft(db, p, fake_llm)
    r = await p["client"].post(f"/api/messages/{mid}/approve")
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["delivery_channel"]) == ("handed_off", "mailto")
    lead = (await p["client"].get(f"/api/leads/{lid}")).json()
    assert lead["status"] == "sent" and lead["followup_due"] is None


async def test_reply_after_draft_blocks_followup_approval(db, producer, fake_llm):
    p = await producer("Ali")
    lid, mid = await _followup_draft(db, p, fake_llm)
    await db.leads.update_one({"_id": ObjectId(lid)}, {"$set": {"status": "replied"}})
    r = await p["client"].post(f"/api/messages/{mid}/approve")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "followup_not_needed"
    assert (await db.messages.find_one({"_id": ObjectId(mid)}))["status"] == "draft"


async def test_same_followup_is_never_sent_twice(db, producer, fake_llm):
    p = await producer("Ali")  # two near-simultaneous taps can leave two drafts of the same step
    lid, mid = await _followup_draft(db, p, fake_llm)
    twin = {**await db.messages.find_one({"_id": ObjectId(mid)}), "_id": ObjectId()}
    await db.messages.insert_one(twin)
    assert (await p["client"].post(f"/api/messages/{mid}/approve")).status_code == 200
    r = await p["client"].post(f"/api/messages/{twin['_id']}/approve")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "followup_not_needed"
    assert (await db.messages.find_one({"_id": twin["_id"]}))["status"] == "draft"


async def test_followups_count_toward_daily_limit(db, producer, fake_llm):
    p = await producer("Ali")
    for kind in ["cold"] * 10 + ["followup"] * 10:
        await _sent(db, p, "another-lead", days=0, kind=kind)
    _, mid = await _followup_draft(db, p, fake_llm)
    r = await p["client"].post(f"/api/messages/{mid}/approve")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "daily_limit"
    assert (await db.messages.find_one({"_id": ObjectId(mid)}))["status"] == "draft"
    yesterday = datetime.now(timezone.utc) - timedelta(days=1, minutes=1)
    await db.messages.update_one({"lead_id": "another-lead", "kind": "followup"}, {"$set": {"approved_at": yesterday}})
    assert (await p["client"].post(f"/api/messages/{mid}/approve")).status_code == 200
