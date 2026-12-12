"""Follow-up emails: when a buyer who has not answered is due one. Computed on read: nothing here drafts,
charges or sends anything; the producer clicks, and approves every email."""
from datetime import datetime, timedelta, timezone

from bson import ObjectId

from app.core.db import get_db
from app.core.markets import market_language, text_language
from app.core.serialize import public_product
from app.models.message import OUTGOING, FollowupOut
from app.services import agent_steps
from app.services.llm_service import generate_json
from app.services.outreach_service import (FALLBACK, OPT_OUT_LINES, email_dead, enforce_outreach_rules,
                                           floors_of,
                                           lead_ref, translate)
from app.services.storefront_service import COMPANY_KEYS

WAIT_DAYS = (4, 6)  # follow-up 1: 4 days after the last email; follow-up 2: 6 days after follow-up 1 (about day 10)
SENT_KINDS = ("cold", "rfq_answer", "followup")


def _at(m: dict) -> datetime | None:
    t = m.get("approved_at") or m.get("created_at")
    if not isinstance(t, datetime):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)  # the store may hand back naive UTC


def followup_due(lead: dict, msgs: list[dict], now: datetime) -> dict | None:
    """{"step", "since", "message_id"} when the lead's last email went unanswered long enough, else None."""
    if lead.get("status") != "sent" or email_dead(lead):
        return None
    at = lambda m: _at(m) or now  # noqa: E731  an undated message counts as just now: it never triggers a follow-up
    out = [m for m in msgs if m.get("direction") == "outbound"]
    if any(m.get("status") in ("draft", "sending") for m in out):
        return None
    sent = sorted((m for m in out if m.get("status") in OUTGOING and m.get("kind") in SENT_KINDS), key=at)
    if not sent:
        return None
    last, n = sent[-1], sum(m["kind"] == "followup" for m in sent)
    if last["kind"] == "rfq_answer":  # it promised details: the next step is the producer's quote, not a nudge
        return None
    since = at(last)
    if n >= len(WAIT_DAYS) or now - since < timedelta(days=WAIT_DAYS[n]):
        return None
    if any(m.get("direction") == "inbound" and at(m) > since for m in msgs):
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


def followup_subject(previous: str, lang: str) -> str:
    """The earlier subject as a reply ("AW:" in German mail apps, "Re:" elsewhere); never "AW: AW: ..."."""
    previous = (previous or "").strip()
    if previous.lower().startswith(("re:", "aw:")):
        return previous
    return f"{'AW' if lang == 'de' else 'Re'}: {previous}"


def fallback_followup(lead: dict, company: dict, url: str | None, lang: str, step: int) -> str:
    """The ready-made follow-up used when the AI is down or its text breaks the outreach rules."""
    lang = text_language(lang, FALLBACK)
    t, fill = FALLBACK[lang], {"company": company["name"], "contact": lead.get("contact_name") or ""}
    parts = [(t["hello_named"] if fill["contact"] else t["hello"]).format(**fill), t[f"followup_{step}"]]
    if url:
        parts.append(t["link"].format(url=url))
    return "\n\n".join([*parts, OPT_OUT_LINES[lang], t["close"].format(**fill)])


async def draft_followup(lead: dict, company: dict, products: list[dict], storefront_url: str | None, due: dict,
                         ui_language: str) -> dict:
    """Puts ONE follow-up draft in the approval queue (never sends). The lead's status is left alone."""
    db, cid, step = get_db(), str(company["_id"]), due["step"]
    lang = market_language(lead.get("country"))
    prev = await db.messages.find_one({"_id": ObjectId(due["message_id"])}) or {}
    pub = [{k: public_product(p).get(k) for k in ("name_tr", "description_tr", "material_or_ingredients", "unit",
                                                  "moq")} for p in products]
    ctx = {"ui_language": ui_language, "buyer_language": lang, "step": step,
           "company": {k: company.get(k) for k in COMPANY_KEYS}, "products": pub,
           "lead": {k: lead.get(k) for k in ("company_name", "country", "contact_name")},
           "previous_email": {"subject": prev.get("subject") or "", "body": prev.get("body") or ""},
           "storefront_url": storefront_url or ""}

    async def call(t):
        out = await generate_json("outreach_followup", ctx, FollowupOut, run_type="outreach_followup",
                                  company_id=cid, timeout=t)
        return out.body

    raw, fell_back = await agent_steps.run_ai_step(
        None, "draft", company, call, lambda: None,
        agent_steps.cache_key("followup", ui_language, lead_ref(lead), str(step)), action="followup_draft")
    body = enforce_outreach_rules(raw, floors_of(products), lang) if raw else None  # also re-checks a demo-cache hit
    used_fb = fell_back or body is None
    if not body:
        body, lang = fallback_followup(lead, company, storefront_url, lang, step), text_language(lang, FALLBACK)
    body_tr, tr_fb = await translate(body, ui_language, company, lang)
    msg = {"lead_id": str(lead["_id"]), "company_id": cid, "direction": "outbound", "kind": "followup",
           "followup_step": step, "language": lang, "subject": followup_subject(prev.get("subject"), lang),
           "body": body, "body_tr": body_tr, "translation_language": ui_language, "translation_fallback": tr_fb,
           "status": "draft", "approved_by": None, "approved_at": None, "delivery_channel": None,
           "reject_reason": None, "fallback": used_fb, "created_at": datetime.now(timezone.utc)}
    msg["_id"] = (await db.messages.insert_one(msg)).inserted_id
    return msg
