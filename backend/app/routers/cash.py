from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.core.clock import tr_today
from app.core.csvutil import MAX_IMPORT
from app.core.db import get_db
from app.core.security import current_company, owned
from app.core.serialize import to_json
from app.core.text import tr_fold
from app.models.cash import CancelIn, FromDealIn, FromQuoteIn, ImportIn, MoneyItemIn, PaymentIn, RecurringIn, SnapshotIn
from app.models.message import OUTGOING
from app.services.cash_import import guess_mapping, parse_row, read_table
from app.services.cash_service import forecast, item_status, remaining
from app.services.fx_service import get_rates

router = APIRouter(prefix="/cash")
SPLITS = {"advance_30_70": [(0.3, "Peşinat %30"), (None, "Bakiye %70")]}  # None = the rest, so no rounding drift
ONE_SHARE = [(None, "Teklif")]
IMPORT_TTL = timedelta(hours=1)


def _err(status, code):
    return HTTPException(status, {"code": code, "message_key": f"errors.{code}"})


def _view(doc: dict) -> dict:
    return to_json(doc) | {"remaining": remaining(doc), "status": item_status(doc)}


def _dump(body) -> dict:  # dates are stored as ISO strings
    return {k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in body.model_dump().items()}


async def _item(item_id: str, company: dict) -> dict:
    return await owned("money_items", item_id, str(company["_id"]))


async def _cas(doc: dict, upd: dict) -> dict:
    """Compare-and-set on `version`: a write based on a stale read matches nothing and gets a 409."""
    v = doc.get("version", 0)
    res = await get_db().money_items.update_one({"_id": doc["_id"], "version": v},
                                                {"$set": upd, "$inc": {"version": 1}})
    if not res.matched_count:
        raise _err(409, "conflict_retry")
    return _view({**doc, **upd, "version": v + 1})


async def _create(db, company: dict, fields: dict) -> dict:
    doc = {"description": "", "issue_date": None, "invoice_no": None, "category": None, "lead_id": None,
           **fields, "company_id": str(company["_id"]), "payments": [], "cancelled": False, "version": 0,
           "created_at": datetime.now(timezone.utc)}
    doc["_id"] = (await db.money_items.insert_one(doc)).inserted_id
    return doc


@router.get("/items")
async def list_items(kind: str | None = None, include_closed: int = 0, company: dict = Depends(current_company)):
    q = {"company_id": str(company["_id"])} | ({"kind": kind} if kind else {})
    docs = await get_db().money_items.find(q).to_list(5000)
    rows = [_view(d) for d in sorted(docs, key=lambda d: d["due_date"])]
    return rows if include_closed else [r for r in rows if r["status"] in ("open", "partly_paid")]


@router.post("/items", status_code=201)
async def add_item(body: MoneyItemIn, company: dict = Depends(current_company)):
    if body.lead_id:
        await owned("leads", body.lead_id, str(company["_id"]))
    return _view(await _create(get_db(), company, _dump(body) | {"source": "manual", "source_ref": None}))


@router.put("/items/{item_id}")
async def update_item(item_id: str, body: MoneyItemIn, company: dict = Depends(current_company)):
    doc = await _item(item_id, company)
    paid = sum(p["amount"] for p in doc.get("payments") or [])
    if body.amount < paid - 0.005:
        raise _err(422, "amount_below_paid")
    upd = _dump(body)
    if body.lead_id:
        await owned("leads", body.lead_id, str(company["_id"]))
    else:
        upd.pop("lead_id")  # omitted: keep the stored link (from-deal/from-quote items)
    return await _cas(doc, upd)


@router.patch("/items/{item_id}")
async def cancel_item(item_id: str, body: CancelIn, company: dict = Depends(current_company)):
    doc = await _item(item_id, company)
    return await _cas(doc, {"cancelled": body.cancelled})


@router.post("/items/{item_id}/payments")
async def add_payment(item_id: str, body: PaymentIn, company: dict = Depends(current_company)):
    doc = await _item(item_id, company)
    if doc.get("cancelled"):
        raise _err(409, "item_cancelled")
    if body.date > tr_today():
        raise _err(422, "payment_in_future")
    if body.amount > remaining(doc) + 0.005:
        raise _err(422, "overpayment")
    return await _cas(doc, {"payments": [*(doc.get("payments") or []), _dump(body)]})


@router.delete("/items/{item_id}/payments/{n}")
async def delete_payment(item_id: str, n: int, company: dict = Depends(current_company)):
    doc = await _item(item_id, company)
    payments = list(doc.get("payments") or [])
    if not 0 <= n < len(payments):
        raise _err(404, "payment_not_found")
    del payments[n]
    return await _cas(doc, {"payments": payments})


def _recurring(body: RecurringIn) -> dict:
    if body.end_date and body.end_date < body.start_date:
        raise _err(422, "invalid_end_date")
    return _dump(body)


@router.get("/recurring")
async def list_recurring(company: dict = Depends(current_company)):
    return to_json(await get_db().recurring_costs.find({"company_id": str(company["_id"])}).to_list(500))


@router.post("/recurring", status_code=201)
async def add_recurring(body: RecurringIn, company: dict = Depends(current_company)):
    doc = _recurring(body) | {"company_id": str(company["_id"]), "created_at": datetime.now(timezone.utc)}
    doc["_id"] = (await get_db().recurring_costs.insert_one(doc)).inserted_id
    return to_json(doc)


@router.put("/recurring/{cost_id}")
async def update_recurring(cost_id: str, body: RecurringIn, company: dict = Depends(current_company)):
    doc = await owned("recurring_costs", cost_id, str(company["_id"]))
    upd = _recurring(body)
    await get_db().recurring_costs.update_one({"_id": doc["_id"]}, {"$set": upd})
    return to_json({**doc, **upd})


@router.delete("/recurring/{cost_id}", status_code=204)
async def delete_recurring(cost_id: str, company: dict = Depends(current_company)):
    doc = await owned("recurring_costs", cost_id, str(company["_id"]))
    await get_db().recurring_costs.delete_one({"_id": doc["_id"]})
    return Response(status_code=204)


@router.put("/snapshot")
async def put_snapshot(body: SnapshotIn, company: dict = Depends(current_company)):
    if body.as_of > tr_today():
        raise _err(422, "invalid_as_of")
    snap = {"as_of": body.as_of.isoformat(), "amounts": dict(body.amounts)}
    await get_db().companies.update_one({"_id": company["_id"]}, {"$set": {"cash_snapshot": snap}})
    return snap


async def _linked(db, cid: str, source: str) -> set[str]:
    return {i["source_ref"] async for i in db.money_items.find({"company_id": cid, "source": source})}


async def _lead_linked(db, cid: str, *sources: str) -> set[str]:
    """Leads that already have a receivable from one of these sources (cancelled ones count, as in _linked)."""
    return {i["lead_id"] async for i in db.money_items.find({"company_id": cid, "source": {"$in": list(sources)}})}


@router.get("/forecast")
async def get_forecast(company: dict = Depends(current_company)):
    db, cid, today = get_db(), str(company["_id"]), tr_today()
    items = await db.money_items.find({"company_id": cid}).to_list(5000)
    costs = await db.recurring_costs.find({"company_id": cid}).to_list(500)
    snapshot = company.get("cash_snapshot")
    rates = await get_rates(db, today)
    done_deals, done_quotes = await _linked(db, cid, "deal"), await _linked(db, cid, "quote")
    sold, deal_leads = await _lead_linked(db, cid, "deal", "quote"), await _lead_linked(db, cid, "deal")  # one sale, one receivable
    leads = await db.leads.find({"company_id": cid, "status": "won"}).to_list(5000)
    quotes = await db.quotes.find({"company_id": cid, "status": {"$in": list(OUTGOING)}}).to_list(5000)
    possible = {
        "deals": [{"lead_id": str(d["_id"]), "company_name": d.get("company_name"), "deal_value": d["deal_value"],
                   "deal_currency": d.get("deal_currency")}
                  for d in leads if d.get("deal_value") and str(d["_id"]) not in done_deals | sold],
        "quotes": [{"quote_id": str(q["_id"]), "lead_id": q["lead_id"], "total": q["total"], "currency": q["currency"],
                    "valid_until": q["valid_until"]}
                   for q in quotes if q["valid_until"] >= today.isoformat() and str(q["_id"]) not in done_quotes
                   and q["lead_id"] not in deal_leads]}
    return forecast(items, costs, snapshot, today, rates) | {"rates": rates, "snapshot": snapshot, "possible": possible}


@router.post("/from-deal/{lead_id}", status_code=201)
async def from_deal(lead_id: str, body: FromDealIn, company: dict = Depends(current_company)):
    db = get_db()
    lead = await owned("leads", lead_id, str(company["_id"]))
    if lead.get("status") != "won" or not lead.get("deal_value") or not lead.get("deal_currency"):
        raise _err(409, "not_won")
    if lead_id in await _lead_linked(db, str(company["_id"]), "deal", "quote"):
        raise _err(409, "already_created")
    doc = await _create(db, company, {
        "kind": "receivable", "counterparty": lead["company_name"], "amount": lead["deal_value"],
        "currency": lead["deal_currency"], "due_date": body.due_date.isoformat(), "source": "deal",
        "source_ref": lead_id, "lead_id": lead_id})
    return _view(doc)


@router.post("/from-quote/{quote_id}", status_code=201)
async def from_quote(quote_id: str, body: FromQuoteIn, company: dict = Depends(current_company)):
    db, cid = get_db(), str(company["_id"])
    quote = await owned("quotes", quote_id, cid)
    if quote.get("status") not in OUTGOING:
        raise _err(409, "quote_not_sent")
    shares = SPLITS.get(quote.get("payment_terms"), ONE_SHARE)
    if len(body.due_dates) != len(shares):
        raise _err(422, "due_dates_mismatch")
    if quote_id in await _linked(db, cid, "quote") or quote["lead_id"] in await _lead_linked(db, cid, "deal"):
        raise _err(409, "already_created")
    lead = await db.leads.find_one({"_id": ObjectId(quote["lead_id"])}) or {}
    out, left = [], quote["total"]
    for (share, desc), due in zip(shares, body.due_dates):
        amount = round(quote["total"] * share, 2) if share else round(left, 2)
        left -= amount
        out.append(_view(await _create(db, company, {
            "kind": "receivable", "counterparty": lead.get("company_name") or "-", "amount": amount,
            "currency": quote["currency"], "due_date": due.isoformat(), "description": desc, "source": "quote",
            "source_ref": quote_id, "lead_id": quote["lead_id"]})))
    return out


@router.post("/import/preview")
async def import_preview(file: UploadFile = File(), company: dict = Depends(current_company)):
    raw = await file.read(MAX_IMPORT + 1)
    if len(raw) > MAX_IMPORT:
        raise _err(413, "file_too_large")
    try:
        headers, rows = await run_in_threadpool(read_table, file.filename or "", raw)
    except ValueError as e:
        raise _err(422, str(e))
    db, now = get_db(), datetime.now(timezone.utc)
    await db.cash_imports.delete_many({"created_at": {"$lt": now - IMPORT_TTL}})  # lazy expiry
    fid = (await db.cash_imports.insert_one({"company_id": str(company["_id"]), "headers": headers, "rows": rows,
                                             "created_at": now})).inserted_id
    return {"file_id": str(fid), "headers": headers, "rows": [[r.get(h, "") for h in headers] for r in rows[:5]],
            "total": len(rows), "mapping": guess_mapping(headers)}


def _dup_key(f: dict) -> tuple:
    """Invoice rows: one key per instalment (invoice, counterparty, due date). Others: the whole row."""
    cp, inv = tr_fold(f["counterparty"]), (f.get("invoice_no") or "").strip()
    if inv:
        return ("inv", inv, cp, f["due_date"])
    return ("row", cp, round(f["amount"], 2), f["currency"], f["due_date"])


@router.post("/import")
async def import_items(body: ImportIn, company: dict = Depends(current_company)):
    db, cid = get_db(), str(company["_id"])
    imp = await owned("cash_imports", body.file_id, cid)
    mapping = body.mapping.model_dump()
    if any(h and h not in imp["headers"] for h in mapping.values()):
        raise _err(422, "validation_error")
    parsed, errors, zero = [], [], 0
    for n, row in enumerate(imp["rows"], start=2):  # row 1 is the header
        fields, reason = parse_row(row, mapping, body.kind, body.default_currency)
        if reason == "zero_amount":
            zero += 1  # already paid: nothing to plan
        elif reason:
            errors.append({"row": n, "reason": reason})
        else:
            parsed.append(fields)
    if errors:
        raise HTTPException(422, {"code": "import_rows_invalid", "message_key": "errors.import_rows_invalid",
                                  "rows": errors})
    # existing items that could collide with the file, narrowed with $in (no row cap, so none can be missed)
    base = {"company_id": cid, "kind": body.kind}
    invs = sorted({f["invoice_no"] for f in parsed if f["invoice_no"]})
    dues = sorted({f["due_date"] for f in parsed if not f["invoice_no"]})
    seen = set()
    for q in ([{"invoice_no": {"$in": invs}}] if invs else []) + ([{"due_date": {"$in": dues}}] if dues else []):
        seen |= {_dup_key(d) async for d in db.money_items.find(base | q)}
    # claim the file before writing: a concurrent confirm of the same file gets 404
    if (await db.cash_imports.delete_one({"_id": imp["_id"], "company_id": cid})).deleted_count != 1:
        raise _err(404, "not_found")
    imported = 0
    for f in parsed:
        k = _dup_key(f)
        if k in seen:
            continue
        if k[0] == "inv":  # a repeated invoice instalment inside the file is a duplicate; identical plain rows can be real
            seen.add(k)
        await _create(db, company, f | {"source": "import", "source_ref": None})
        imported += 1
    return {"imported": imported, "skipped_duplicates": len(parsed) - imported, "skipped_zero": zero}
