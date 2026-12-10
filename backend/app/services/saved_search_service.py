"""Weekly buyer search: a finished finder search that paid plans keep running every Monday (GitHub Actions cron)."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.core.db import get_db

PAID_PLANS = ("start", "pro", "house")
MAX_ACTIVE = 3


def _err(status: int, code: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message_key": f"errors.{code}"})


def is_paid(company: dict) -> bool:
    return not company.get("is_demo_company") and (company.get("billing") or {}).get("plan") in PAID_PLANS


def iso_week(now: datetime) -> str:
    return (now.astimezone(timezone.utc) + timedelta(hours=3)).strftime("%G-W%V")  # Turkey is UTC+3 all year


async def _check_can_activate(db, company: dict) -> None:
    if company.get("is_demo_company"):
        raise _err(409, "not_for_demo")
    if not is_paid(company):
        raise _err(402, "paid_plan_required")
    if await db.saved_searches.count_documents({"company_id": str(company["_id"]), "active": True}) >= MAX_ACTIVE:
        raise _err(409, "saved_search_limit")


async def save_from_job(db, company: dict, job: dict) -> dict:
    res = job.get("result") or {}
    if job.get("kind") != "lead_discovery" or job.get("status") != "done" or not res.get("product_id"):
        raise _err(409, "job_not_ready")
    cid = str(company["_id"])
    key = {"company_id": cid, "product_id": res["product_id"], "country": res["country"],
           "buyer_type": res["buyer_type"]}
    existing = await db.saved_searches.find_one(key)
    if not (existing and existing.get("active")):
        await _check_can_activate(db, company)
    seen = set(res.get("seen_domains") or [])
    if existing:
        upd = {"active": True, "seen_domains": sorted(seen | set(existing.get("seen_domains") or []))}
        await db.saved_searches.update_one({"_id": existing["_id"]}, {"$set": upd})
        return {**existing, **upd}
    doc = {**key, "country_name": res.get("country_name") or res["country"], "active": True,
           "created_at": datetime.now(timezone.utc), "last_run_at": None, "last_run_week": None,
           "last_job_id": None, "last_result": None, "last_found": 0, "seen_domains": sorted(seen)}
    doc["_id"] = (await db.saved_searches.insert_one(doc)).inserted_id
    return doc


async def set_active(db, company: dict, saved: dict, active: bool) -> dict:
    if active and not saved.get("active"):
        await _check_can_activate(db, company)
    await db.saved_searches.update_one({"_id": saved["_id"]}, {"$set": {"active": active}})
    return {**saved, "active": active}


async def list_for(company: dict) -> list[dict]:
    db, cid = get_db(), str(company["_id"])
    names = {str(p["_id"]): p.get("name_tr", "") async for p in db.products.find({"company_id": cid}, {"name_tr": 1})}
    rows = await db.saved_searches.find({"company_id": cid}).sort([("created_at", 1)]).to_list(20)
    paid = is_paid(company)
    return [{**r, "product_name": names.get(r["product_id"], ""), "paused": bool(r.get("active")) and not paid}
            for r in rows]
