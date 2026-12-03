from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.core.db import get_db
from app.core.ratelimit import RateLimiter
from app.core.security import current_company, current_user
from app.core.serialize import to_json
from app.models.business import PROFILE_VERSION, BusinessProfileIn, ProfileDraftOut
from app.services import agent_steps
from app.services.business_service import (LOW_MARGIN_PCT, STAGES, crm_stage, fallback_profile, ledger_row,
                                           profile_context, read_profile)
from app.services.llm_service import generate_json

router = APIRouter(prefix="/business")
_draft_limiter = RateLimiter(10, 86400)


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
            cache_key=agent_steps.cache_key("profile", ui, cid), restore=lambda d: ProfileDraftOut.model_validate(d))
        await agent_steps.finish_job(job_id, {"draft": ProfileDraftOut.model_validate(draft).model_dump(),
                                              "source": "template" if fell_back else "llm"})

    agent_steps.spawn(run(), job_id)
    return {"job_id": job_id}
