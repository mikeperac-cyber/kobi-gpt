"""WhatsApp sending: only for buyers who wrote to the producer, always through the one approval path."""
from datetime import datetime, timezone

import pytest

from app.core.text import normalize_phone
from app.services import outreach_service
from tests.test_outreach import _lead

PHONE = "+49401234567"


async def _draft(db, p, lead_id, kind):
    now = datetime.now(timezone.utc)
    r = await db.messages.insert_one({
        "lead_id": lead_id, "company_id": p["company"]["id"], "direction": "outbound", "kind": kind,
        "language": "de", "subject": "Ihre Anfrage", "body": "Guten Tag", "body_tr": "Merhaba",
        "status": "draft", "approved_by": None, "approved_at": None, "delivery_channel": None,
        "reject_reason": None, "fallback": False, "created_at": now})
    return str(r.inserted_id)


@pytest.fixture
def no_email(monkeypatch):
    async def boom(*a, **k):
        raise AssertionError("email must not be sent for a WhatsApp approval")
    monkeypatch.setattr(outreach_service, "deliver", boom)


def test_normalize_phone():
    assert normalize_phone("0049 89 1234567") == "+49891234567"
    assert normalize_phone("") == ""
    with pytest.raises(ValueError):
        normalize_phone("12")


async def test_whatsapp_approve_for_rfq_lead(db, producer, no_email):
    p = await producer("Ali")
    lid = await _lead(db, p, source="rfq", phone=PHONE)
    mid = await _draft(db, p, lid, "rfq_answer")
    r = await p["client"].post(f"/api/messages/{mid}/approve", json={"channel": "whatsapp"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "handed_off" and r.json()["delivery_channel"] == "whatsapp"
    assert (await db.leads.find_one({"company_name": "Nuss GmbH"}))["status"] != "sent"  # hand-off: producer confirms


async def test_whatsapp_allowed_after_inbound_reply(db, producer, no_email):
    p = await producer("Ali")
    lid = await _lead(db, p, phone=PHONE)
    await db.messages.insert_one({"lead_id": lid, "company_id": p["company"]["id"], "direction": "inbound",
                                  "kind": "reply", "status": "received", "body": "Ja, bitte",
                                  "created_at": datetime.now(timezone.utc)})
    mid = await _draft(db, p, lid, "reply")
    r = await p["client"].post(f"/api/messages/{mid}/approve", json={"channel": "whatsapp"})
    assert r.status_code == 200, r.text


async def test_whatsapp_refused_for_cold_lead_stays_draft(db, producer, no_email):
    p = await producer("Ali")
    lid = await _lead(db, p, phone=PHONE)
    mid = await _draft(db, p, lid, "cold")
    r = await p["client"].post(f"/api/messages/{mid}/approve", json={"channel": "whatsapp"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "whatsapp_not_allowed"
    m = await db.messages.find_one({"kind": "cold"})
    assert m["status"] == "draft" and m["approved_at"] is None


async def test_whatsapp_refused_without_phone(db, producer, no_email):
    p = await producer("Ali")
    lid = await _lead(db, p, source="rfq")
    mid = await _draft(db, p, lid, "rfq_answer")
    r = await p["client"].post(f"/api/messages/{mid}/approve", json={"channel": "whatsapp"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "no_phone"


async def test_approve_without_body_is_email(db, producer):
    p = await producer("Ali")
    lid = await _lead(db, p, source="rfq", phone=PHONE)
    mid = await _draft(db, p, lid, "rfq_answer")
    r = await p["client"].post(f"/api/messages/{mid}/approve")
    assert r.status_code == 200 and r.json()["delivery_channel"] == "mailto"


async def test_approvals_lists_phone_and_whatsapp_ok(db, producer):
    p = await producer("Ali")
    await _draft(db, p, await _lead(db, p, source="rfq", phone=PHONE, company_name="Rfq GmbH"), "rfq_answer")
    await _draft(db, p, await _lead(db, p, phone=PHONE, company_name="Kalt GmbH"), "cold")
    msgs = (await p["client"].get("/api/approvals")).json()["messages"]
    by = {m["lead"]["company_name"]: m["lead"] for m in msgs}
    assert by["Rfq GmbH"]["phone"] == PHONE and by["Rfq GmbH"]["whatsapp_ok"] is True
    assert by["Kalt GmbH"]["whatsapp_ok"] is False


def test_national_numbers_without_country_code_are_refused():
    # "040 1234567" is a Hamburg number written the German way: "+040..." would open a wrong WhatsApp chat
    for raw in ("040 1234567", "0171 2345678", "(040) 123 456-0"):
        with pytest.raises(ValueError):
            normalize_phone(raw)
    assert normalize_phone("+49 (0)40 1234567") == "+49401234567"


def test_page_phone_in_national_format_is_not_taken():
    from app.services.lead_search_service import company_phones
    assert company_phones("Tel.: 040 / 123 456-0") == []
