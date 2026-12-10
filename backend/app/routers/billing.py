from datetime import datetime, timezone
from typing import Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.db import get_db
from app.core.security import current_company, current_user, require_admin
from app.core.serialize import to_json
from app.services import billing_service as bs

router = APIRouter(prefix="/billing")
admin = APIRouter(prefix="/admin/billing", dependencies=[Depends(require_admin)])

Plan = Literal["trial", "start", "pro", "house"]


class RequestIn(BaseModel):
    want: Literal["start", "pro", "pack"]
    note: str = Field(default="", max_length=500)


class GrantIn(BaseModel):
    credits: int = Field(gt=0, le=100000)
    note: str = Field(min_length=1, max_length=200)  # e.g. "EFT 12.12" or "beta, ödeme yok"
    eur: float | None = Field(default=None, ge=0, le=100000)  # what they paid, if anything


class PlanIn(BaseModel):
    plan: Plan


class ConfigIn(BaseModel):
    prices: dict[str, int] = Field(default_factory=dict)
    plans: dict[Plan, dict[Literal["credits", "eur"], float]] = Field(default_factory=dict)


@router.get("")
async def my_billing(company: dict = Depends(current_company)):
    c = await bs.account(company["_id"])
    cfg = await bs.config()
    usage = await get_db().credit_ledger.find({"company_id": str(company["_id"])}).to_list(2000)
    usage.sort(key=lambda x: x["created_at"], reverse=True)
    open_req = await get_db().credit_requests.find_one({"company_id": str(company["_id"]), "status": "open"})
    b = c.get("billing") or {}
    return {"plan": b.get("plan"), "period": b.get("period"), "plan_credits": b.get("plan_credits", 0),
            "extra_credits": b.get("extra_credits", 0), "balance": bs.balance(c), "unlimited": bs.unlimited(c), "demo": bool(c.get("is_demo_company")),
            "prices": cfg["prices"], "plans": cfg["plans"], "pack": cfg["pack"],
            "history": [{k: x.get(k) for k in ("delta", "kind", "action", "note", "created_at")} for x in to_json(usage[:50])],
            "open_request": to_json(open_req) if open_req else None}


@router.post("/request", status_code=201)
async def request_credits(body: RequestIn, user: dict = Depends(current_user), company: dict = Depends(current_company)):
    """No card payments yet: the producer asks, the owner arranges payment and grants the credits."""
    db, cid = get_db(), str(company["_id"])
    if await db.credit_requests.find_one({"company_id": cid, "status": "open"}):
        raise HTTPException(409, {"code": "request_open", "message_key": "errors.request_open"})
    doc = {"company_id": cid, "company_name": company.get("name"), "email": user.get("email"), "want": body.want,
           "note": body.note.strip(), "status": "open", "created_at": datetime.now(timezone.utc)}
    doc["_id"] = (await db.credit_requests.insert_one(doc)).inserted_id
    return to_json(doc)


@admin.get("")
async def overview():
    db, cfg = get_db(), await bs.config()
    month_start = bs.month()
    rows = []
    async for c in db.companies.find({"is_demo_company": {"$ne": True}}):
        cid = str(c["_id"])
        c = await bs.account(cid)
        led = await db.credit_ledger.find({"company_id": cid}).to_list(5000)
        used = -sum(x["delta"] for x in led if x["kind"] == "usage" and bs.month(x["created_at"].replace(tzinfo=timezone.utc)) == month_start)
        b = c.get("billing") or {}
        rows.append({"id": cid, "name": c.get("name"), "plan": b.get("plan"), "plan_credits": b.get("plan_credits", 0),
                     "extra_credits": b.get("extra_credits", 0), "used_this_month": used,
                     # list price of the plan, to compare with what they really paid while there is no checkout
                     "plan_eur": cfg["plans"].get(b.get("plan"), {}).get("eur", 0),
                     "paid_eur": sum(x.get("eur") or 0 for x in led)})
    rows.sort(key=lambda r: -r["used_this_month"])
    reqs = await db.credit_requests.find({"status": "open"}).to_list(500)
    reqs.sort(key=lambda r: r["created_at"])
    return {"companies": rows, "requests": to_json(reqs), "config": cfg}


async def _company(company_id: str) -> str:
    if not ObjectId.is_valid(company_id) or not await get_db().companies.find_one({"_id": ObjectId(company_id)}):
        raise HTTPException(404, {"code": "not_found", "message_key": "errors.not_found"})
    return company_id


@admin.post("/{company_id}/grant")
async def grant(company_id: str, body: GrantIn, user: dict = Depends(current_user)):
    await bs.grant(await _company(company_id), body.credits, body.note.strip(), str(user["_id"]), body.eur)
    await get_db().credit_requests.update_many({"company_id": company_id, "status": "open"}, {"$set": {"status": "done"}})
    return {"ok": True}


@admin.put("/{company_id}/plan")
async def set_plan(company_id: str, body: PlanIn, user: dict = Depends(current_user)):
    await bs.set_plan(await _company(company_id), body.plan, str(user["_id"]))
    await get_db().credit_requests.update_many({"company_id": company_id, "status": "open"}, {"$set": {"status": "done"}})
    return {"ok": True}


@admin.put("/config")
async def put_config(body: ConfigIn):
    bad = [k for k, v in body.prices.items() if k not in bs.DEFAULT_PRICES or not 0 <= v <= 1000]
    if bad:
        raise HTTPException(422, {"code": "validation_error", "message_key": "errors.validation_error", "fields": bad})
    await get_db().billing_config.update_one({"_id": "main"}, {"$set": {"prices": body.prices, "plans": body.plans}},
                                             upsert=True)
    return await bs.config()


@admin.post("/requests/{request_id}/close")
async def close_request(request_id: str):
    if not ObjectId.is_valid(request_id):
        raise HTTPException(404, {"code": "not_found", "message_key": "errors.not_found"})
    await get_db().credit_requests.update_one({"_id": ObjectId(request_id)}, {"$set": {"status": "closed"}})
    return {"ok": True}
