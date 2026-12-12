import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile

from app.core.csvutil import MAX_IMPORT, parse_csv
from app.core.db import get_db
from app.core.markets import company_market, require_market
from app.core.ratelimit import RateLimiter
from app.core.security import current_company, current_user, owned
from app.core.serialize import to_json
from app.core.text import EMAIL as _EMAIL
from app.core.text import normalize_phone
from app.models.lead import PATCHABLE, STATUSES, AcceptIn, DiscoverIn, ImportIn, LeadIn, LoyalIn, PhoneIn, PitchIn, StatusIn
from app.services import billing_service
from app.services import agent_steps
from app.services.business_service import crm_stage
from app.services.followup_service import due_for, due_map
from app.services.lead_discovery_service import STEPS, discover
from app.services.lead_search_service import domain_of
from app.services.outreach_service import outbound_counts
from app.services.pitch_service import make_pitch
from app.services.storefront_service import published_url
from app.services.scoring import score_for_company

router = APIRouter(prefix="/leads")
pipeline_router = APIRouter()
IMPORT_TTL = timedelta(hours=1)
_discover_limiter = RateLimiter(5, 86400)


def _err(status, code):
    return HTTPException(status, {"code": code, "message_key": f"errors.{code}"})


def _note(s: str) -> str:
    s = (s or "").strip()
    if not s:
        raise _err(422, "source_note_required")
    return s


async def _make(db, company: dict, source: str, fields: dict, note: str, now) -> dict:
    lead = {**fields, "company_id": str(company["_id"]), "source": source, "source_note": note, "status": "new",
            "is_demo": False, "is_hot": False, "created_at": now}
    s = await score_for_company(db, company, lead)
    lead["score"], lead["score_breakdown"] = s["total"], s["breakdown"]
    lead["_id"] = (await db.leads.insert_one(lead)).inserted_id
    return lead


_SORTS = {"score": [("score", -1), ("created_at", -1)], "created_at": [("created_at", -1)],
          None: [("is_hot", -1), ("score", -1), ("created_at", -1)]}  # default: hot (RFQ) first, then score, newest


@router.get("")
async def list_leads(response: Response, sort: str | None = None, status: str | None = None,
                     limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                     company: dict = Depends(current_company)):
    q = {"company_id": str(company["_id"])}
    if status:
        if status not in STATUSES:
            raise _err(422, "validation_error")
        q["status"] = status
    db = get_db()
    response.headers["X-Total-Count"] = str(await db.leads.count_documents(q))
    order = _SORTS.get(sort, _SORTS[None]) + [("_id", -1)]  # _id: stable pages on ties
    docs = await db.leads.find(q).sort(order).skip(offset).limit(limit).to_list(limit)
    due = await due_map(db, q["company_id"])
    return [{**d, "stage": crm_stage(d), "followup_due": to_json(due.get(d["id"]))} for d in to_json(docs)]


@router.post("", status_code=201)
async def add_lead(body: LeadIn, company: dict = Depends(current_company)):
    note = _note(body.source_note)
    f = {**body.model_dump(exclude={"source_note"}), "country": body.country.upper()}
    if f["email"] and not _EMAIL.match(f["email"]):
        raise _err(422, "validation_error")
    return to_json(await _make(get_db(), company, "manual", f, note, datetime.now(timezone.utc)))


@router.post("/import/preview")
async def import_preview(file: UploadFile = File(), company: dict = Depends(current_company)):
    raw = await file.read(MAX_IMPORT + 1)
    if len(raw) > MAX_IMPORT:
        raise _err(413, "file_too_large")
    headers, rows = parse_csv(raw)
    db, now = get_db(), datetime.now(timezone.utc)
    await db.lead_imports.delete_many({"created_at": {"$lt": now - IMPORT_TTL}})  # lazy expiry
    fid = (await db.lead_imports.insert_one({"company_id": str(company["_id"]), "headers": headers, "rows": rows,
                                             "created_at": now})).inserted_id
    return {"file_id": str(fid), "headers": headers, "rows": [[r.get(h, "") for h in headers] for r in rows[:5]],
            "total": len(rows)}


@router.post("/import")
async def import_leads(body: ImportIn, company: dict = Depends(current_company)):
    db, cid = get_db(), str(company["_id"])
    note = _note(body.source_note)
    imp = await owned("lead_imports", body.file_id, cid)
    m = body.mapping
    imported, skipped, errors = 0, 0, []
    seen = {d["email"].lower() async for d in db.leads.find({"company_id": cid, "email": {"$ne": ""}})}
    now = datetime.now(timezone.utc)
    default_cc = await company_market(db, cid) or ""  # no market: a row without a country is skipped, never Germany

    for n, row in enumerate(imp["rows"], start=2):  # row 1 = header
        def get(k):
            col = getattr(m, k)
            return (row.get(col) or "").strip() if col else ""

        name, country, email = get("company_name"), get("country").upper() or default_cc, get("email")
        try:
            phone = normalize_phone(get("phone"))
        except ValueError:
            phone = None
        if not name:
            reason = "no_company_name"
        elif not re.fullmatch(r"[A-Z]{2}", country):
            reason = "bad_country"
        elif email and not _EMAIL.match(email):
            reason = "bad_email"
        elif email.lower() in seen:
            reason = "duplicate"
        elif phone is None:
            reason = "bad_phone"
        else:
            reason = None
        if reason:
            skipped += 1
            errors.append({"row": n, "reason": reason})
            continue
        if email:
            seen.add(email.lower())
        await _make(db, company, "csv_import", {"company_name": name, "country": country,
                    "contact_name": get("contact_name"), "email": email, "website": get("website") or None,
                    "notes": get("notes"), "phone": phone}, note, now)
        imported += 1
    await db.lead_imports.delete_one({"_id": imp["_id"]})
    return {"imported": imported, "skipped": skipped, "errors": errors}


@router.post("/discover")
async def start_discover(body: DiscoverIn, user: dict = Depends(current_user),
                         company: dict = Depends(current_company)):
    db, cid = get_db(), str(company["_id"])
    product = await owned("products", body.product_id, cid)
    await require_market(db, cid)  # before credits are checked: an unset market costs nothing
    more = {}
    if body.previous_job_id:
        if company.get("is_demo_company"):  # demo searches come from the demo cache and would repeat
            raise _err(409, "not_for_demo")
        prev = await owned("jobs", body.previous_job_id, cid)
        if prev.get("kind") != "lead_discovery" or prev.get("status") != "done":
            raise _err(409, "job_not_ready")
        res = prev.get("result") or {}
        more = {"exclude_domains": res.get("seen_domains") or [], "avoid_queries": res.get("queries") or []}
    _discover_limiter.check(cid)
    await billing_service.require(company, "lead_search")  # fail fast, before the job starts
    job_id = await agent_steps.create_job(db, cid, "lead_discovery", STEPS)
    ui = user.get("ui_language", "tr")

    async def run():
        await agent_steps.finish_job(job_id, await discover(job_id, company, product, body, ui, **more))

    agent_steps.spawn(run(), job_id)
    return {"job_id": job_id}


@router.post("/discover/{job_id}/accept")
async def accept_candidates(job_id: str, body: AcceptIn, company: dict = Depends(current_company)):
    db, cid = get_db(), str(company["_id"])
    job = await owned("jobs", job_id, cid)
    if job.get("kind") != "lead_discovery" or job.get("status") != "done":
        raise _err(409, "job_not_ready")
    cands = (job.get("result") or {}).get("candidates") or []
    if any(not 0 <= i < len(cands) for i in body.indexes):
        raise _err(422, "validation_error")
    known = set()  # domains of every existing lead (any status), by website and by email
    async for d in db.leads.find({"company_id": cid}, {"website": 1, "email": 1}):
        known |= {domain_of(d["website"]) if d.get("website") else "", domain_of(d["email"].split("@")[-1]) if d.get("email") else ""}
    known.discard("")
    created, skipped, now = [], [], datetime.now(timezone.utc)
    for i in dict.fromkeys(body.indexes):  # a repeated index is handled once
        c, slot = cands[i], f"result.candidates.{i}.lead_id"
        # claim the slot atomically so overlapping accepts (double click) cannot both create a lead
        if (await db.jobs.update_one({"_id": job["_id"], slot: None}, {"$set": {slot: "pending"}})).modified_count == 0:
            skipped.append({"index": i, "reason": "already_added"})
            continue
        try:
            if c["domain"] in known:
                await db.jobs.update_one({"_id": job["_id"]}, {"$set": {slot: None}})
                skipped.append({"index": i, "reason": "duplicate"})
                continue
            lead = await _make(db, company, "web_search", {
                "company_name": c["company_name"], "country": c["country"], "contact_name": "", "email": c["email"] or "", "phone": c.get("phone") or "",
                "website": c["website"], "notes": c["fit_reason"], "buyer_type": c["buyer_type"],
                "evidence": c["evidence"], "source_url": c["source_url"], "verified": bool(c.get("verified")),
                "fit": c.get("fit")}, c["source_url"][:200], now)
        except BaseException:
            await db.jobs.update_one({"_id": job["_id"]}, {"$set": {slot: None}})
            raise
        await db.jobs.update_one({"_id": job["_id"]}, {"$set": {slot: str(lead["_id"])}})
        known.add(c["domain"])
        created.append(str(lead["_id"]))
    return {"created": created, "skipped": skipped}


@router.post("/{lead_id}/pitch")
async def pitch(lead_id: str, body: PitchIn, company: dict = Depends(current_company),
                user: dict = Depends(current_user)):
    await require_market(get_db(), str(company["_id"]))  # buyer-facing text needs the market
    cid = str(company["_id"])
    lead = await owned("leads", lead_id, cid)
    product = await owned("products", body.product_id, cid)
    if lead["status"] == "do_not_contact":
        raise _err(409, "do_not_contact")
    return await make_pitch(lead, company, product, await published_url(cid), user.get("ui_language", "tr"))


@router.get("/{lead_id}")
async def get_lead(lead_id: str, company: dict = Depends(current_company)):
    doc = await owned("leads", lead_id, str(company["_id"]))
    lead = to_json(doc)
    return {**lead, "stage": crm_stage(lead), "followup_due": to_json(await due_for(get_db(), doc))}


@router.patch("/{lead_id}/phone")
async def set_phone(lead_id: str, body: PhoneIn, company: dict = Depends(current_company)):
    lead = await owned("leads", lead_id, str(company["_id"]))
    await get_db().leads.update_one({"_id": lead["_id"]}, {"$set": {"phone": body.phone}})
    return to_json({**lead, "phone": body.phone})


@router.patch("/{lead_id}/loyal")
async def set_loyal(lead_id: str, body: LoyalIn, company: dict = Depends(current_company)):
    lead = await owned("leads", lead_id, str(company["_id"]))
    if lead["status"] != "won":
        raise _err(409, "not_won")
    await get_db().leads.update_one({"_id": lead["_id"]}, {"$set": {"loyal": body.loyal}})
    lead = {**lead, "loyal": body.loyal}
    return {**to_json(lead), "stage": crm_stage(lead)}


@router.patch("/{lead_id}")
async def patch_lead(lead_id: str, body: StatusIn, company: dict = Depends(current_company)):
    lead = await owned("leads", lead_id, str(company["_id"]))
    if body.status not in STATUSES or body.status not in PATCHABLE:
        raise _err(422, "validation_error")
    if lead["status"] == "do_not_contact" and body.status != "do_not_contact":
        raise _err(409, "lead_blocked")  # once opted out, stays
    patch: dict = {"status": body.status}
    if body.status == "won":
        if body.deal_value is None or body.deal_currency is None:
            raise _err(422, "deal_value_required")
        patch.update(deal_value=body.deal_value, deal_currency=body.deal_currency, won_at=datetime.now(timezone.utc))
    await get_db().leads.update_one({"_id": lead["_id"]}, {"$set": patch})
    return to_json({**lead, **patch})


@pipeline_router.get("/pipeline/stats")
async def pipeline_stats(company: dict = Depends(current_company)):
    db, cid = get_db(), str(company["_id"])
    own = {"company_id": cid}
    return {"leads": await db.leads.count_documents(own),
            **await outbound_counts(db, own),
            "replies": await db.messages.count_documents({**own, "direction": "inbound"}),
            **await outbound_counts(db, own, "quotes"),
            "won": await db.leads.count_documents({**own, "status": "won"})}
