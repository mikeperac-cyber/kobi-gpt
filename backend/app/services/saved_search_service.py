"""Weekly buyer search: a finished finder search that paid plans keep running every Monday (GitHub Actions cron)."""
import logging
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import HTTPException

from app.core.config import get_settings
from app.core.db import get_db
from app.core.markets import company_market
from app.models.lead import DiscoverIn
from app.services import agent_steps, billing_service, outreach_service
from app.services.lead_discovery_service import STEPS, discover

log = logging.getLogger(__name__)
STALE = timedelta(minutes=15)  # a run still "running" after this was cut off (timeout, redeploy)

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


def is_due(saved: dict, company: dict, week: str) -> bool:
    return bool(saved.get("active")) and is_paid(company) and saved.get("last_run_week") != week


def _ts(t: datetime | None) -> float:
    if not isinstance(t, datetime):
        return 0.0  # never run: first in line
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


async def _due(db, week: str) -> list[tuple[dict, dict]]:
    companies: dict[str, dict | None] = {}
    out = []
    async for saved in db.saved_searches.find({"active": True}):
        cid = saved["company_id"]
        if cid not in companies:
            # no target market: not due (and not charged) until the producer picks one
            companies[cid] = await company_market(db, cid) and await db.companies.find_one({"_id": ObjectId(cid)})
        if companies[cid] and is_due(saved, companies[cid], week):
            out.append((saved, companies[cid]))
    return sorted(out, key=lambda x: _ts(x[0].get("last_run_at")))


DIGEST = {
    "tr": ("Bu hafta {n} yeni alıcı bulundu",
           "Merhaba,\n\nHaftalık aramanız {product} için {country} pazarında {n} yeni alıcı buldu.\n\n"
           "Sonuçları görün ve listenize ekleyin:\n{link}\n\nKOBİ-GPT"),
    "en": ("{n} new buyers found this week",
           "Hello,\n\nYour weekly search found {n} new buyers for {product} in {country}.\n\n"
           "See them and add them to your list:\n{link}\n\nKOBİ-GPT"),
}


async def _digest(owner: dict, saved: dict, product: dict, job_id: str, n: int, week: str) -> None:
    provider = outreach_service.get_email_provider()
    if not provider or not owner.get("email"):
        return
    subject, body = DIGEST["en" if owner.get("ui_language") == "en" else "tr"]
    fill = {"n": n, "product": product.get("name_tr", ""), "country": saved.get("country_name") or saved["country"],
            "link": f"{get_settings().frontend_origin}/leads?find={job_id}"}
    try:
        await provider.send(owner["email"], subject.format(**fill), body.format(**fill), sender_name="KOBİ-GPT",
                            reply_to=None, key=f"weekly-{saved['_id']}-{week}")
    except Exception:  # the producer still sees the results in the app
        log.warning("weekly digest email failed", exc_info=True)


async def run_one_due(db, now: datetime) -> dict:
    """Runs ONE due weekly search to completion (the cron calls again until remaining is 0)."""
    week = iso_week(now)
    await db.saved_searches.update_many(
        {"last_result": "running", "last_run_week": week, "last_run_at": {"$lt": now - STALE}},
        {"$set": {"last_result": "error"}})
    await db.system.update_one({"_id": "weekly_search"}, {"$set": {"last_call_at": now}}, upsert=True)
    due = await _due(db, week)
    if not due:
        return {"ran": None, "remaining": 0}
    saved, company = due[0]
    sid = saved["_id"]
    # claim first, only if no other call did: a crash, a retry or two calls at once never run (or charge) it twice
    claimed = await db.saved_searches.update_one({"_id": sid, "last_run_week": {"$ne": week}}, {"$set": {
        "last_run_week": week, "last_result": "running", "last_run_at": now}})
    if not claimed.modified_count:
        return {"ran": None, "remaining": len(due) - 1}
    upd: dict = {"last_result": "error"}
    try:
        await billing_service.require(company, "lead_search")
    except HTTPException:
        upd = {"last_result": "no_credits"}
    else:
        try:
            upd = await _run(db, saved, company, week)
        except Exception:
            log.exception("weekly search %s failed", sid)
    await db.saved_searches.update_one({"_id": sid}, {"$set": upd})
    return {"ran": str(sid), "remaining": len(due) - 1}


async def _run(db, saved: dict, company: dict, week: str) -> dict:
    cid = saved["company_id"]
    product = await db.products.find_one({"_id": ObjectId(saved["product_id"]), "company_id": cid})
    if not product:
        return {"last_result": "error"}
    owner = await db.users.find_one({"_id": ObjectId(company["owner_id"])}) or {}
    body = DiscoverIn(product_id=saved["product_id"], country=saved["country"],
                      country_name=saved.get("country_name") or saved["country"], buyer_type=saved["buyer_type"])
    job_id = await agent_steps.create_job(db, cid, "lead_discovery", STEPS)
    try:
        result = await discover(job_id, company, product, body, owner.get("ui_language", "tr"),
                                exclude_domains=saved.get("seen_domains") or [])
    except Exception as e:
        await agent_steps.fail_job(job_id, repr(e))
        raise
    await agent_steps.finish_job(job_id, result)
    found = sum(1 for c in result["candidates"] if c.get("verified"))
    status = {"no_results": "nothing_new", "search_unavailable": "error", "not_checked": "error"}.get(result.get("reason"), "found")
    if status == "found" and found:
        await _digest(owner, saved, product, job_id, found, week)
    return {"last_result": status, "last_job_id": job_id, "last_found": found,
            "seen_domains": sorted(set(saved.get("seen_domains") or []) | set(result.get("seen_domains") or []))}
