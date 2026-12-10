"""Follow-up emails: when a buyer who has not answered is due one. Computed on read: nothing here drafts,
charges or sends anything; the producer clicks, and approves every email."""
from datetime import datetime, timedelta, timezone

WAIT_DAYS = (4, 6)  # follow-up 1: 4 days after the last email; follow-up 2: 6 days after follow-up 1 (about day 10)
SENT_KINDS = ("cold", "rfq_answer", "followup")


def _at(m: dict) -> datetime:
    t = m.get("approved_at") or m["created_at"]
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t  # the store may hand back naive UTC


def followup_due(lead: dict, msgs: list[dict], now: datetime) -> dict | None:
    """{"step", "since", "message_id"} when the lead's last email went unanswered long enough, else None."""
    if lead.get("status") != "sent":
        return None
    out = [m for m in msgs if m.get("direction") == "outbound"]
    if any(m.get("status") in ("draft", "sending") for m in out):
        return None
    sent = sorted((m for m in out if m.get("status") == "sent" and m.get("kind") in SENT_KINDS), key=_at)
    if not sent:
        return None
    last, n = sent[-1], sum(m["kind"] == "followup" for m in sent)
    since = _at(last)
    if n >= len(WAIT_DAYS) or now - since < timedelta(days=WAIT_DAYS[n]):
        return None
    if any(m.get("direction") == "inbound" and _at(m) > since for m in msgs):
        return None
    return {"step": n + 1, "since": since, "message_id": str(last["_id"])}


async def due_for(db, lead: dict, now: datetime | None = None) -> dict | None:
    msgs = await db.messages.find({"company_id": lead["company_id"], "lead_id": str(lead["_id"])}).to_list(None)
    return followup_due(lead, msgs, now or datetime.now(timezone.utc))


async def due_map(db, cid: str, now: datetime | None = None) -> dict[str, dict]:
    """lead id -> due follow-up, for every lead of the company that is due one."""
    now = now or datetime.now(timezone.utc)
    leads = await db.leads.find({"company_id": cid, "status": "sent"}).to_list(None)
    msgs: dict[str, list[dict]] = {}
    if leads:
        async for m in db.messages.find({"company_id": cid, "lead_id": {"$in": [str(x["_id"]) for x in leads]}}):
            msgs.setdefault(m["lead_id"], []).append(m)
    due = {str(x["_id"]): followup_due(x, msgs.get(str(x["_id"]), []), now) for x in leads}
    return {k: v for k, v in due.items() if v}
