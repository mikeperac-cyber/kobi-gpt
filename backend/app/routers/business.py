from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends

from app.core.clock import tr_today
from app.core.db import get_db
from app.core.ratelimit import RateLimiter
from app.core.security import current_company, current_user
from app.core.serialize import to_json
from app.models.business import PROFILE_VERSION, BusinessProfileIn, ProfileDraftOut, PulseOut
from app.services import billing_service
from app.services import agent_steps
from app.services.analytics_service import week_key
from app.services.business_service import (ACTION_LINKS, LOW_MARGIN_PCT, STAGES, check_narrative, compute_pulse_metrics,
                                           crm_stage, fallback_profile, fallback_pulse, ledger_row, profile_context,
                                           read_profile)
from app.services.cash_service import forecast
from app.services.fx_service import get_rates
from app.services.llm_service import LLMError, generate_json

router = APIRouter(prefix="/business")
_draft_limiter = RateLimiter(10, 86400)
_pulse_limiter = RateLimiter(10, 86400)


@router.get("/ledger")
async def ledger(company: dict = Depends(current_company)):
    docs = await get_db().products.find({"company_id": str(company["_id"])}).to_list(500)
    rows = sorted((ledger_row(d) for d in docs), key=lambda r: r["name_tr"])
    return {"rows": rows, "missing_cost": sum(r["unit_cost"] is None for r in rows),
            "low_margin": sum(r["margin_pct"] is not None and r["margin_pct"] < LOW_MARGIN_PCT for r in rows)}


@router.get("/crm")
async def crm(company: dict = Depends(current_company)):
    leads = await get_db().leads.find({"company_id": str(company["_id"])},
                                      {"status": 1, "loyal": 1, "deal_value": 1, "deal_currency": 1}).to_list(5000)
    counts, totals = dict.fromkeys(STAGES, 0), {}
    closed = 0
    for d in leads:
        st = crm_stage(d)
        if st == "closed":
            closed += 1
            continue
        counts[st] += 1
        if st in ("active", "loyal") and d.get("deal_value") and d.get("deal_currency"):  # as dashboard.roi: never converted
            totals[d["deal_currency"]] = totals.get(d["deal_currency"], 0) + d["deal_value"]
    return {"stages": [{"stage": k, "count": v} for k, v in counts.items()], "closed": closed,
            "won_totals": [{"currency": c, "amount": round(v, 2)} for c, v in sorted(totals.items())]}


@router.get("/profile")
async def get_profile(company: dict = Depends(current_company)):
    return to_json(read_profile(company) | {"exists": bool(company.get("profile"))})


@router.put("/profile")
async def put_profile(body: BusinessProfileIn, company: dict = Depends(current_company)):
    profile = body.model_dump() | {"version": PROFILE_VERSION, "updated_at": datetime.now(timezone.utc)}
    await get_db().companies.update_one({"_id": company["_id"]}, {"$set": {"profile": profile}})
    return to_json(profile)


@router.post("/profile/draft")
async def draft_profile(user: dict = Depends(current_user), company: dict = Depends(current_company)):
    db, cid = get_db(), str(company["_id"])
    _draft_limiter.check(cid)
    await billing_service.require(company, "profile_draft")  # fail fast, before the job starts
    job_id = await agent_steps.create_job(db, cid, "profile_draft", ["profile"])
    ui = user.get("ui_language", "tr")

    async def run():
        products = await db.products.find({"company_id": cid}).to_list(20)
        country = ((await db.markets.find_one({"company_id": cid})) or {}).get("country_code") or "DE"

        async def call(t):
            return await generate_json("business_profile_draft", profile_context(company, products, ui), ProfileDraftOut,
                                       run_type="profile_draft", company_id=cid, timeout=t)

        draft, fell_back = await agent_steps.run_ai_step(
            job_id, "profile", company, call, lambda: fallback_profile(company, products, country, ui),
            cache_key=agent_steps.cache_key("profile", ui, cid), restore=lambda d: ProfileDraftOut.model_validate(d), action="profile_draft")
        await agent_steps.finish_job(job_id, {"draft": ProfileDraftOut.model_validate(draft).model_dump(),
                                              "source": "template" if fell_back else "llm"})

    agent_steps.spawn(run(), job_id)
    return {"job_id": job_id}


async def _cash_lines(company: dict) -> dict | None:
    """Plain forecast arithmetic for the Pulse card. Shown beside the AI text, never part of its prompt context."""
    db, cid = get_db(), str(company["_id"])
    items = await db.money_items.find({"company_id": cid}).to_list(5000)
    costs = await db.recurring_costs.find({"company_id": cid}).to_list(500)
    if not items and not costs:
        return None
    today = tr_today()
    f = forecast(items, costs, company.get("cash_snapshot"), today, await get_rates(db, today))
    nxt = f["months"][1]
    return {"next_month_net": nxt["net"], "next_month_net_try": nxt["net_try"],
            "overdue_receivables": f["overdue_receivables"]["totals"],
            "short_cash_month": (f["short_cash"] or {}).get("month"),
            "has_snapshot": bool(company.get("cash_snapshot"))}  # no snapshot: a missing shortfall means "unknown", not "none"


@router.get("/pulse")
async def get_pulse(company: dict = Depends(current_company)):
    doc = await get_db().business_pulses.find_one({"company_id": str(company["_id"])}, sort=[("created_at", -1)])
    at = doc and doc["created_at"].replace(tzinfo=doc["created_at"].tzinfo or timezone.utc)  # mongo returns naive UTC
    return {"pulse": to_json(doc) if doc else None,
            "stale": not doc or datetime.now(timezone.utc) - at > timedelta(days=7),
            "cash": await _cash_lines(company)}


@router.post("/pulse")
async def make_pulse(user: dict = Depends(current_user), company: dict = Depends(current_company)):
    db, cid = get_db(), str(company["_id"])
    _pulse_limiter.check(cid)
    await billing_service.require(company, "business_pulse")  # fail fast, before the job starts
    job_id = await agent_steps.create_job(db, cid, "business_pulse", ["metrics", "narrative"])
    ui = user.get("ui_language", "tr")

    async def run():
        now = datetime.now(timezone.utc)
        metrics = await compute_pulse_metrics(db, cid, now)
        await agent_steps._set_step(job_id, "metrics", status="done", source="template", elapsed_ms=0)

        async def call(t):
            out = await generate_json("business_pulse", {"metrics": metrics, "ui_language": ui, "links": list(ACTION_LINKS)},
                                      PulseOut, run_type="business_pulse", company_id=cid, timeout=t)
            checked = check_narrative(out, metrics)
            if not checked.headline and not checked.highlights:  # nothing survived: use the template, not an empty "AI summary"
                raise LLMError("narrative emptied by the number check")
            return checked

        narrative, fell_back = await agent_steps.run_ai_step(job_id, "narrative", company, call,
                                                             lambda: fallback_pulse(metrics, ui), action="business_pulse")
        doc = {"company_id": cid, "week": week_key(now), "metrics": metrics, "narrative": narrative.model_dump(),
               "source": "template" if fell_back else "llm", "ui_language": ui, "created_at": now}
        await db.business_pulses.insert_one(doc)
        await agent_steps.finish_job(job_id, {"pulse": to_json(doc)})

    agent_steps.spawn(run(), job_id)
    return {"job_id": job_id}
