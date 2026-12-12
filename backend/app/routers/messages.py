from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends

from app.core.db import get_db
from app.core.markets import require_market
from app.core.security import current_company, current_user, owned
from app.core.serialize import to_json
from app.models.message import ApproveIn, DraftIn, MessageEditIn, RejectIn, ReplyIn
from app.services import outreach_service as svc
from app.services.followup_service import draft_followup, due_for
from app.services.storefront_service import published_url

router = APIRouter()


async def _products(cid: str) -> list[dict]:
    return await get_db().products.find({"company_id": cid}).to_list(100)


@router.get("/leads/{lead_id}/messages")
async def lead_messages(lead_id: str, company: dict = Depends(current_company)):
    cid = str(company["_id"])
    await owned("leads", lead_id, cid)
    docs = await get_db().messages.find({"lead_id": lead_id, "company_id": cid}).to_list(500)
    docs.sort(key=lambda m: m["created_at"].timestamp() if m.get("created_at") else 0)
    return to_json(docs)


@router.post("/leads/{lead_id}/draft", status_code=201)
async def draft(lead_id: str, body: DraftIn, company: dict = Depends(current_company),
                user: dict = Depends(current_user)):
    await require_market(get_db(), str(company["_id"]))  # buyer-facing text needs the market
    cid = str(company["_id"])
    lead = await owned("leads", lead_id, cid)
    if lead["status"] == "do_not_contact":
        raise svc.err(409, "do_not_contact")
    if svc.email_dead(lead) and not await svc.whatsapp_allowed(get_db(), lead):
        raise svc.err(409, "email_bounced")
    url = await published_url(cid)
    msg = await svc.draft_first_contact(lead, company, await _products(cid), url, body.tone,
                                        user.get("ui_language", "tr"))
    return to_json(msg)


@router.post("/leads/{lead_id}/followup", status_code=201)
async def followup(lead_id: str, company: dict = Depends(current_company), user: dict = Depends(current_user)):
    await require_market(get_db(), str(company["_id"]))  # buyer-facing text needs the market
    cid = str(company["_id"])
    lead = await owned("leads", lead_id, cid)
    if lead["status"] == "do_not_contact":
        raise svc.err(409, "do_not_contact")
    due = await due_for(get_db(), lead)
    if not due:
        raise svc.err(409, "not_due")
    msg = await draft_followup(lead, company, await _products(cid), await published_url(cid), due,
                               user.get("ui_language", "tr"))
    return to_json(msg)


@router.post("/leads/{lead_id}/reply")
async def reply(lead_id: str, body: ReplyIn, company: dict = Depends(current_company),
                user: dict = Depends(current_user)):
    await require_market(get_db(), str(company["_id"]))  # buyer-facing text needs the market
    cid = str(company["_id"])
    lead = await owned("leads", lead_id, cid)
    if lead["status"] == "do_not_contact":
        raise svc.err(409, "do_not_contact")
    return to_json(await svc.analyze_reply(lead, company, await _products(cid), body.text,
                                           user.get("ui_language", "tr")))


@router.put("/messages/{message_id}")
async def edit(message_id: str, body: MessageEditIn, company: dict = Depends(current_company),
               user: dict = Depends(current_user)):
    cid = str(company["_id"])
    msg = await owned("messages", message_id, cid)
    return to_json(await svc.edit_message(msg, body.subject, body.body, company, await _products(cid),
                                          user.get("ui_language", "tr")))


@router.post("/messages/{message_id}/approve")
async def approve(message_id: str, body: ApproveIn | None = None, company: dict = Depends(current_company),
                  user: dict = Depends(current_user)):
    await require_market(get_db(), str(company["_id"]))  # buyer-facing text needs the market
    msg = await owned("messages", message_id, str(company["_id"]))
    return to_json(await svc.approve_and_send(get_db(), msg["_id"], user, company, (body or ApproveIn()).channel))


@router.post("/messages/{message_id}/reject")
async def reject(message_id: str, body: RejectIn, company: dict = Depends(current_company)):
    msg = await owned("messages", message_id, str(company["_id"]))
    if msg["status"] != "draft":
        raise svc.err(409, "not_draft")
    upd = {"status": "rejected", "reject_reason": body.reason.strip()}
    await get_db().messages.update_one({"_id": msg["_id"]}, {"$set": upd})
    db = get_db()  # lead goes back to "new" if this was its only draft
    if not await db.messages.count_documents({"lead_id": msg["lead_id"], "status": "draft"}):
        await db.leads.update_one({"_id": ObjectId(msg["lead_id"]), "status": "draft_ready"},
                                  {"$set": {"status": "new"}})
    return to_json({**msg, **upd})


@router.get("/approvals")
async def approvals(company: dict = Depends(current_company)):
    db, cid = get_db(), str(company["_id"])
    drafts = await db.messages.find({"company_id": cid, "status": "draft"}).to_list(500)
    drafts.sort(key=lambda m: m["created_at"].timestamp(), reverse=True)
    leads = {str(x["_id"]): x async for x in db.leads.find({"company_id": cid})}
    summary = lambda lead: {"company_name": lead.get("company_name"), "email": lead.get("email"),  # noqa: E731
                            "contact_name": lead.get("contact_name"), "country": lead.get("country"),
                            "is_demo": bool(lead.get("is_demo")), "phone": lead.get("phone") or ""}
    replied = {m["lead_id"] async for m in db.messages.find({"company_id": cid, "direction": "inbound"}, {"lead_id": 1})}
    for m in drafts:
        lead = leads.get(m["lead_id"], {})
        m["lead"] = {**summary(lead), "whatsapp_ok": bool(lead.get("phone")) and (
            lead.get("source") == "rfq" or m["lead_id"] in replied)}
    # a hard-bounced address leaves the queue: only a WhatsApp route can still carry a message, never a quote
    drafts = [m for m in drafts if m["lead"]["whatsapp_ok"] or not svc.email_dead(leads.get(m["lead_id"], {}))]
    quotes = await db.quotes.find({"company_id": cid, "status": "draft"}).to_list(500)
    quotes = [q for q in quotes if not svc.email_dead(leads.get(q["lead_id"], {}))]
    quotes.sort(key=lambda q: q["created_at"].timestamp(), reverse=True)
    for q in quotes:
        q["lead"] = summary(leads.get(q["lead_id"], {}))
    return {"messages": to_json(drafts), "quotes": to_json(quotes), "direct_send": svc.get_email_provider() is not None,
            "watch": await _watch(db, cid, leads), "hand_offs": await _hand_offs(db, cid)}


async def _watch(db, cid: str, leads: dict) -> list[dict]:
    """Emails the service took over 24 hours ago with no delivery report since."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    out = []
    for kind, coll in (("message", db.messages), ("quote", db.quotes)):
        async for d in coll.find({"company_id": cid, "status": "accepted", "approved_at": {"$lt": cutoff}}):
            out.append({"kind": kind, "id": str(d["_id"]), "lead_id": d.get("lead_id"), "approved_at": d["approved_at"],
                        "company_name": leads.get(d.get("lead_id"), {}).get("company_name")})
    return to_json(sorted(out, key=lambda w: w["approved_at"]))


async def _hand_offs(db, cid: str) -> dict:
    """How many hand-offs to the mail app or WhatsApp the producer confirmed with "Gönderdim"."""
    docs = [d for coll in (db.messages, db.quotes)
            async for d in coll.find({"company_id": cid, "status": "handed_off"}, {"producer_confirmed_at": 1})]
    return {"total": len(docs), "confirmed": sum(bool(d.get("producer_confirmed_at")) for d in docs)}


@router.post("/messages/{message_id}/confirm-sent")
async def confirm_sent(message_id: str, company: dict = Depends(current_company)):
    """The producer says the hand-off to their mail app or WhatsApp really went out."""
    msg = await owned("messages", message_id, str(company["_id"]))
    return to_json(await svc.confirm_sent(get_db(), "message", msg))
