from datetime import datetime, timedelta, timezone

from bson import ObjectId

from app.services.followup_service import followup_due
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
