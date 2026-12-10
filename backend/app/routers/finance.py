from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.core.clock import tr_today
from app.core.db import get_db
from app.core.ratelimit import RateLimiter
from app.core.security import current_company, current_user
from app.core.serialize import to_json
from app.models.finance import AdviceOut
from app.services import agent_steps, billing_service
from app.services.finance_service import check_advice, complete, fallback_advice, findings
from app.services.fx_service import get_rates
from app.services.llm_service import LLMError, generate_json

router = APIRouter(prefix="/finance")
_limiter = RateLimiter(10, 86400)  # same budget as the business pulse


@router.get("/advice")
async def get_advice(company: dict = Depends(current_company)):
    doc = await get_db().finance_reviews.find_one({"company_id": str(company["_id"])}, sort=[("created_at", -1)])
    at = doc and doc["created_at"].replace(tzinfo=doc["created_at"].tzinfo or timezone.utc)  # mongo returns naive UTC
    return {"review": to_json(doc) if doc else None, "stale": not doc or datetime.now(timezone.utc) - at > timedelta(days=7)}


@router.post("/advice")
async def make_advice(user: dict = Depends(current_user), company: dict = Depends(current_company)):
    db, cid, today = get_db(), str(company["_id"]), tr_today()
    if await db.jobs.find_one({"company_id": cid, "kind": "finance_review", "status": "running"}):  # a second tab must not charge twice
        raise HTTPException(409, {"code": "review_running", "message_key": "errors.review_running"})
    items = await db.money_items.find({"company_id": cid}).to_list(5000)
    costs = await db.recurring_costs.find({"company_id": cid}).to_list(500)
    found = findings(items, costs, company.get("cash_snapshot"), await db.products.find({"company_id": cid}).to_list(1000),
                     today, await get_rates(db, today))
    if found:
        _limiter.check(cid)  # an empty run costs nothing, not even a daily slot
        await billing_service.require(company, "finance_review")  # fail fast, before the job starts
    job_id = await agent_steps.create_job(db, cid, "finance_review", ["findings", "advice"])
    ui = user.get("ui_language", "tr")

    async def run():
        await agent_steps._set_step(job_id, "findings", status="done", source="template", elapsed_ms=0)
        if not found:  # nothing to explain: no AI call, no charge
            await agent_steps._set_step(job_id, "advice", status="done", source="template", elapsed_ms=0)
            await agent_steps.finish_job(job_id, {"review": None, "empty": True, "has_data": bool(items or costs)})
            return

        async def call(t):
            out = await generate_json("finance_advice", {"findings": found, "ui_language": ui}, AdviceOut,
                                      run_type="finance_review", company_id=cid, timeout=t)
            checked = check_advice(out, found)
            if not checked.items:  # nothing survived: use the template, not an empty "AI" review
                raise LLMError("advice emptied by the number check")
            return checked

        advice, fell_back = await agent_steps.run_ai_step(job_id, "advice", company, call, lambda: fallback_advice(found, ui),
                                                          action="finance_review")
        doc = {"company_id": cid, "findings": found, "advice": complete(advice, found, ui).model_dump(),
               "source": "template" if fell_back else "llm", "ui_language": ui, "created_at": datetime.now(timezone.utc)}
        doc["_id"] = (await db.finance_reviews.insert_one(doc)).inserted_id
        await agent_steps.finish_job(job_id, {"review": to_json(doc)})

    agent_steps.spawn(run(), job_id)
    return {"job_id": job_id}
