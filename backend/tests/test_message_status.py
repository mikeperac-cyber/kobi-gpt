"""How far an approved message or quote got: handed_off (mail app / WhatsApp), accepted (email service took it),
delivered / bounced (email service told us, signed webhook). Old 'sent' records are counted apart as inflated."""
import base64
import hashlib
import hmac
import json
import time

import pytest
from bson import ObjectId

from app.core.config import get_settings
from tests.test_approval_gate import _draft, mail  # noqa: F401  (fixture)
from tests.test_outreach import _llm
from tests.test_quotes import _rates, lead as quote_lead, make as make_quote  # noqa: F401  (fixture)

SECRET = "whsec_" + base64.b64encode(b"test-signing-key-123").decode()
OTHER = "whsec_" + base64.b64encode(b"wrong-key").decode()


def _sig(body: str, secret: str, ts: int, msg_id: str) -> str:
    key = base64.b64decode(secret.removeprefix("whsec_"))
    return "v1," + base64.b64encode(hmac.new(key, f"{msg_id}.{ts}.{body}".encode(), hashlib.sha256).digest()).decode()


def _signed(body: str, secret: str = SECRET, ts: int | None = None, msg_id: str | None = None) -> dict:
    ts = int(time.time()) if ts is None else ts
    msg_id = msg_id or f"msg_{ObjectId()}"
    return {"svix-id": msg_id, "svix-timestamp": str(ts), "svix-signature": _sig(body, secret, ts, msg_id),
            "content-type": "application/json"}


def _event(ref: str | None, email_id="id-1", kind="email.delivered", **data) -> str:
    tags = {"kobi_ref": ref} if ref else {}
    return json.dumps({"type": kind, "created_at": "2026-12-12T10:00:00Z",
                       "data": {"email_id": email_id, "tags": tags, **data}})


async def _post(client, body: str, **kw):
    return await client.post("/api/webhooks/resend", content=body, headers=_signed(body, **kw))


@pytest.fixture
def hook_secret(monkeypatch):
    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", SECRET)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _accepted(db, p, fake_llm, **over):
    fake_llm.responses = _llm()
    lid, mid = await _draft(db, p, **over)
    r = await p["client"].post(f"/api/messages/{mid}/approve")
    assert r.status_code == 200, r.text
    return lid, mid


# --- states set at approval ------------------------------------------------------------------------------------

async def test_mail_app_hand_off_leaves_the_lead_uncontacted(db, producer, fake_llm):
    fake_llm.responses = _llm()
    p = await producer("Ali")
    lid, mid = await _draft(db, p)
    m = (await p["client"].post(f"/api/messages/{mid}/approve")).json()
    assert m["status"] == "handed_off" and m["delivery_channel"] == "mailto" and not m.get("provider_message_id")
    assert (await db.leads.find_one({"_id": ObjectId(lid)}))["status"] == "draft_ready"


async def test_producer_confirms_a_hand_off_went_out(db, producer, fake_llm):
    fake_llm.responses = _llm()
    p = await producer("Ali")
    lid, mid = await _draft(db, p)
    await p["client"].post(f"/api/messages/{mid}/approve")
    r = await p["client"].post(f"/api/messages/{mid}/confirm-sent")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "handed_off" and r.json()["producer_confirmed_at"]  # still not proven by the app
    assert (await db.leads.find_one({"_id": ObjectId(lid)}))["status"] == "sent"


async def test_only_a_hand_off_can_be_confirmed(db, producer, fake_llm, mail):  # noqa: F811
    p = await producer("Ali")
    _, mid = await _accepted(db, p, fake_llm)
    assert (await p["client"].post(f"/api/messages/{mid}/confirm-sent")).status_code == 409


async def test_email_service_approval_is_accepted_and_tagged(db, producer, fake_llm, mail):  # noqa: F811
    p = await producer("Ali")
    lid, mid = await _accepted(db, p, fake_llm)
    m = await db.messages.find_one({"_id": ObjectId(mid)})
    assert m["status"] == "accepted" and m["delivery_channel"] == "fake" and m["provider_message_id"] == "id-1"
    assert mail.sent[0]["key"] == f"message-{mid}"  # the provider turns this key into the kobi_ref tag
    assert (await db.leads.find_one({"_id": ObjectId(lid)}))["status"] == "sent"


def test_resend_payload_carries_the_reference_tag(monkeypatch):
    import asyncio

    from app.services import email_service as es
    sent = {}

    class R:
        def raise_for_status(self): ...
        def json(self): return {"id": "abc"}

    class C:
        def __init__(self, **kw): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): ...
        async def post(self, url, json, headers): sent.update(json); return R()

    monkeypatch.setattr(es.httpx, "AsyncClient", C)
    assert asyncio.run(es.ResendProvider().send("a@b.de", "s", "b", sender_name="X", reply_to=None,
                                                key="message-65f0")) == "abc"
    assert sent["tags"] == [{"name": "kobi_ref", "value": "message-65f0"}]


# --- the signed webhook --------------------------------------------------------------------------------------

async def test_signed_delivered_event_marks_delivered(db, client, producer, fake_llm, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    _, mid = await _accepted(db, p, fake_llm)
    assert (await _post(client, _event(f"message-{mid}"))).status_code == 200
    m = await db.messages.find_one({})
    assert m["status"] == "delivered" and m["delivered_at"]


async def test_any_matching_signature_is_accepted(db, client, producer, fake_llm, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    _, mid = await _accepted(db, p, fake_llm)
    body, ts, sid = _event(f"message-{mid}"), int(time.time()), "msg_rotating"
    h = {"svix-id": sid, "svix-timestamp": str(ts), "content-type": "application/json",
         "svix-signature": f"{_sig(body, OTHER, ts, sid)} {_sig(body, SECRET, ts, sid)}"}  # old key, then new key
    assert (await client.post("/api/webhooks/resend", content=body, headers=h)).status_code == 200
    assert (await db.messages.find_one({}))["status"] == "delivered"


async def test_the_raw_body_is_what_is_signed(db, client, producer, fake_llm, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    _, mid = await _accepted(db, p, fake_llm)
    body = _event(f"message-{mid}")
    h = _signed(body)
    reformatted = json.dumps(json.loads(body), indent=2)  # same JSON, different bytes
    assert (await client.post("/api/webhooks/resend", content=reformatted, headers=h)).status_code == 401


@pytest.mark.parametrize("headers", [
    lambda b: _signed(b, secret=OTHER),
    lambda b: _signed(b, ts=int(time.time()) - 3600),  # replayed an hour later
    lambda b: {"content-type": "application/json"},
])
async def test_unsigned_or_stale_event_changes_nothing(db, client, producer, fake_llm, mail, hook_secret,  # noqa: F811
                                                        headers):
    p = await producer("Ali")
    _, mid = await _accepted(db, p, fake_llm)
    body = _event(f"message-{mid}")
    assert (await client.post("/api/webhooks/resend", content=body, headers=headers(body))).status_code == 401
    assert (await db.messages.find_one({}))["status"] == "accepted"


async def test_webhook_off_without_secret(client):
    assert (await _post(client, _event("message-x"))).status_code == 404


async def test_event_before_its_row_is_kept_and_applied_when_the_row_lands(db, client, producer, fake_llm,
                                                                           mail, hook_secret):  # noqa: F811
    fake_llm.responses = _llm()
    p = await producer("Ali")
    _, mid = await _draft(db, p, email="hans@mueller.de")
    early = _event(f"message-{mid}", to=["hans@mueller.de"])  # Resend was faster than our final write
    assert (await _post(client, early, msg_id="msg_early")).status_code == 200
    ev = await db.webhook_events.find_one({"_id": "msg_early"})
    assert ev["applied"] is False and ev["ref"] == f"message-{mid}" and ev["email_id"] == "id-1"
    assert "hans@mueller.de" not in json.dumps(ev, default=str)  # no recipient address is stored
    await p["client"].post(f"/api/messages/{mid}/approve")
    assert (await db.messages.find_one({}))["status"] == "delivered"
    assert (await db.webhook_events.find_one({"_id": "msg_early"}))["applied"] is True


async def test_event_for_a_missing_row_is_acknowledged_and_kept(db, client, hook_secret):
    ref = f"message-{ObjectId()}"
    assert (await _post(client, _event(ref), msg_id="msg_orphan")).status_code == 200  # never 404: no retry storm
    assert (await db.webhook_events.find_one({"_id": "msg_orphan"}))["applied"] is False


async def test_emails_that_are_not_messages_or_quotes_are_acknowledged(db, client, hook_secret):
    for body in (_event(None, email_id="digest-1"), _event("weekly-abc-2026-50"),
                 _event("message-x", kind="email.opened")):
        assert (await _post(client, body)).status_code == 200
    assert await db.webhook_events.count_documents({"applied": None}) == 3  # stored, nothing to apply


async def test_tags_are_read_as_an_object_only(db, client, producer, fake_llm, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    _, mid = await _accepted(db, p, fake_llm)
    body = json.dumps({"type": "email.delivered", "created_at": "2026-12-12T10:00:00Z",
                       "data": {"email_id": "id-1", "tags": [{"name": "kobi_ref", "value": f"message-{mid}"}]}})
    assert (await _post(client, body)).status_code == 200
    assert (await db.messages.find_one({}))["status"] == "accepted"  # the send format is not the webhook format


async def test_a_redelivered_event_is_applied_once(db, client, producer, fake_llm, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    _, mid = await _accepted(db, p, fake_llm)
    assert (await _post(client, _event(f"message-{mid}"), msg_id="msg_same")).status_code == 200
    bounce = _event(f"message-{mid}", kind="email.bounced", bounce={"type": "Permanent"})
    assert (await _post(client, bounce, msg_id="msg_same")).status_code == 200  # same svix-id: already handled
    assert (await db.messages.find_one({}))["status"] == "delivered"


async def test_a_hand_off_is_never_upgraded(db, client, producer, fake_llm, hook_secret):
    fake_llm.responses = _llm()
    p = await producer("Ali")
    _, mid = await _draft(db, p)
    await p["client"].post(f"/api/messages/{mid}/approve")
    await db.messages.update_one({}, {"$set": {"provider_message_id": "id-1"}})
    await _post(client, _event(f"message-{mid}"))
    assert (await db.messages.find_one({}))["status"] == "handed_off"


# --- bounces, complaints, delays -----------------------------------------------------------------------------

async def test_hard_bounce_flags_the_lead_out_of_the_queue(db, client, producer, fake_llm, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    lid, mid = await _accepted(db, p, fake_llm, email="hans@mueller.de")
    bounce = _event(f"message-{mid}", kind="email.bounced", bounce={"type": "Permanent", "subType": "General"})
    assert (await _post(client, bounce)).status_code == 200
    assert (await db.messages.find_one({"_id": ObjectId(mid)}))["status"] == "bounced"
    lead = await db.leads.find_one({"_id": ObjectId(lid)})
    assert lead["email_bounced_at"] and lead["email_bounced"] == "hans@mueller.de"
    fake_llm.responses = _llm()
    nxt = await p["client"].post(f"/api/leads/{lid}/draft", json={})
    assert nxt.status_code == 409 and nxt.json()["detail"]["message_key"] == "errors.email_bounced"
    assert (await p["client"].get("/api/approvals")).json()["messages"] == []


async def test_soft_bounce_keeps_the_lead(db, client, producer, fake_llm, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    lid, mid = await _accepted(db, p, fake_llm)
    await _post(client, _event(f"message-{mid}", kind="email.bounced", bounce={"type": "Temporary"}))
    assert (await db.messages.find_one({}))["status"] == "bounced"
    assert not (await db.leads.find_one({"_id": ObjectId(lid)})).get("email_bounced_at")


async def test_spam_complaint_stops_all_contact(db, client, producer, fake_llm, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    lid, mid = await _accepted(db, p, fake_llm)
    await _post(client, _event(f"message-{mid}"))
    assert (await _post(client, _event(f"message-{mid}", kind="email.complained"))).status_code == 200
    assert (await db.messages.find_one({}))["complained_at"]
    assert (await db.leads.find_one({"_id": ObjectId(lid)}))["status"] == "do_not_contact"


async def test_failed_send_is_shown_to_the_producer(db, client, producer, fake_llm, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    lid, mid = await _accepted(db, p, fake_llm)
    body = _event(f"message-{mid}", kind="email.failed", failed={"reason": "reached_daily_quota"})
    assert (await _post(client, body)).status_code == 200
    m = await db.messages.find_one({})
    assert (m["status"], m["failed_reason"]) == ("failed", "reached_daily_quota")
    [n] = (await p["client"].get("/api/dashboard")).json()["notifications"]
    assert n["message_key"] == "dashboard.notif.email_failed" and n["lead_id"] == lid
    assert (await p["client"].get("/api/pipeline/stats")).json()["messages_failed"] == 1


async def test_accepted_for_a_day_goes_on_the_watch_list(db, producer, fake_llm, mail):  # noqa: F811
    from datetime import datetime, timedelta, timezone
    p = await producer("Ali")
    _, old = await _accepted(db, p, fake_llm)
    await db.messages.update_one({"_id": ObjectId(old)},
                                 {"$set": {"approved_at": datetime.now(timezone.utc) - timedelta(hours=25)}})
    _, fresh = await _accepted(db, p, fake_llm)
    watch = (await p["client"].get("/api/approvals")).json()["watch"]
    assert [w["id"] for w in watch] == [old] and watch[0]["kind"] == "message" and watch[0]["lead_id"]


async def test_queue_shows_the_confirm_rate(db, producer, fake_llm):
    p = await producer("Ali")
    ids = []
    for _ in range(2):
        fake_llm.responses = _llm()
        _, mid = await _draft(db, p)
        await p["client"].post(f"/api/messages/{mid}/approve")
        ids.append(mid)
    await p["client"].post(f"/api/messages/{ids[0]}/confirm-sent")
    assert (await p["client"].get("/api/approvals")).json()["hand_offs"] == {"total": 2, "confirmed": 1}


async def test_delay_is_noted_without_changing_status(db, client, producer, fake_llm, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    _, mid = await _accepted(db, p, fake_llm)
    assert (await _post(client, _event(f"message-{mid}", kind="email.delivery_delayed"))).status_code == 200
    m = await db.messages.find_one({})
    assert m["status"] == "accepted" and m["delivery_delayed_at"]


# --- quotes get the same states ------------------------------------------------------------------------------

@pytest.mark.usefixtures("_rates")
async def test_quote_hand_off_does_not_mark_the_lead_quoted(db, producer):
    p = await producer("Ali")
    lid = await quote_lead(p)
    q = (await make_quote(p, lid)).json()
    r = await p["client"].post(f"/api/quotes/{q['id']}/approve")
    assert r.json()["status"] == "handed_off"
    assert (await db.leads.find_one({}))["status"] == "new"
    r = await p["client"].post(f"/api/quotes/{q['id']}/confirm-sent")
    assert r.status_code == 200 and r.json()["producer_confirmed_at"]
    assert (await db.leads.find_one({}))["status"] == "quoted"


@pytest.mark.usefixtures("_rates")
async def test_emailed_quote_is_accepted_then_delivered(db, client, producer, mail, hook_secret):  # noqa: F811
    p = await producer("Ali")
    lid = await quote_lead(p)
    await db.leads.update_one({}, {"$set": {"email": "hans@mueller.de"}})
    q = (await make_quote(p, lid)).json()
    r = await p["client"].post(f"/api/quotes/{q['id']}/approve")
    assert (r.json()["status"], r.json()["provider_message_id"]) == ("accepted", "id-1")
    assert (await db.leads.find_one({}))["status"] == "quoted"
    assert (await _post(client, _event(f"quote-{q['id']}"))).status_code == 200
    assert (await db.quotes.find_one({}))["status"] == "delivered"
    # an approved quote still opens its trade documents
    assert (await p["client"].get(f"/api/quotes/{q['id']}/documents/proforma")).status_code == 200


# --- counts --------------------------------------------------------------------------------------------------

async def test_pipeline_stats_split_and_old_sent_apart(producer, db):
    p = await producer("Ali")
    cid = str((await db.companies.find_one({}))["_id"])
    await db.messages.insert_many([{"company_id": cid, "direction": "outbound", "status": s}
                                   for s in ("handed_off", "accepted", "accepted", "delivered", "bounced", "failed",
                                             "sent", "draft")])
    await db.quotes.insert_many([{"company_id": cid, "status": s} for s in ("handed_off", "delivered", "sent")])
    j = (await p["client"].get("/api/pipeline/stats")).json()
    assert (j["messages_handed_off"], j["messages_accepted"], j["messages_delivered"], j["messages_bounced"],
            j["messages_failed"], j["messages_sent_inflated"]) == (1, 2, 1, 1, 1, 1)
    assert (j["quotes_handed_off"], j["quotes_accepted"], j["quotes_delivered"], j["quotes_bounced"],
            j["quotes_sent_inflated"]) == (1, 0, 1, 0, 1)
    assert "messages_sent" not in j and "quotes_sent" not in j


# --- the AI's first draft is kept ----------------------------------------------------------------------------

async def test_first_ai_draft_survives_edits(db, producer, fake_llm):
    fake_llm.responses = _llm()
    p = await producer("Ali")
    _, mid = await _draft(db, p)
    first = await db.messages.find_one({"_id": ObjectId(mid)})
    for text in ("Guten Tag, erste Änderung.", "Guten Tag, zweite Änderung."):
        fake_llm.responses = _llm()
        r = await p["client"].put(f"/api/messages/{mid}", json={"subject": "Neu", "body": text})
        assert r.status_code == 200, r.text
    m = await db.messages.find_one({"_id": ObjectId(mid)})
    assert (m["first_subject"], m["first_body"]) == (first["subject"], first["body"])
    assert m["body"].startswith("Guten Tag, zweite")
