"""Plans and credits. Each AI action has a credit price; a company's balance is its monthly plan allowance
(expires at month end) plus extra credits (never expire). Credits are taken only after the AI step succeeded,
so a failed step costs nothing. House companies (the owner's own) and demo companies are never charged.

No payments here: an admin grants credits (e.g. after a bank transfer) and the app records what each company
would have paid, to test the prices before card checkout exists.
"""
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException

from app.core.clock import TR
from app.core.db import get_db

WELCOME_CREDITS = 60  # one storefront, a customs code and a few drafts

# credits per action; admins can override them (billing_config)
DEFAULT_PRICES = {
    "storefront": 10, "storefront_section": 1, "gtip": 2, "compliance_report": 5, "lead_search": 5,
    "outreach_draft": 1, "reply_analysis": 1, "lead_pitch": 1, "business_pulse": 2, "profile_draft": 1,
    "product_draft": 1, "form_draft": 1, "ad_copy": 2, "finance_review": 3, "document_draft": 2,
    "followup_draft": 1,
}
# monthly allowance and the list price in EUR (shown, not charged yet)
DEFAULT_PLANS = {
    "trial": {"credits": 0, "eur": 0},
    "start": {"credits": 200, "eur": 40},
    "pro": {"credits": 600, "eur": 90},
    "house": {"credits": 0, "eur": 0},  # the owner's own companies: unlimited, free
}
PACK = {"credits": 100, "eur": 20}  # an extra credit pack


def month(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(TR).strftime("%Y-%m")


def no_credits() -> HTTPException:
    return HTTPException(402, {"code": "no_credits", "message_key": "errors.no_credits"})


async def config() -> dict:
    doc = await get_db().billing_config.find_one({"_id": "main"}) or {}
    plans = {k: {**v, **(doc.get("plans") or {}).get(k, {})} for k, v in DEFAULT_PLANS.items()}
    return {"prices": {**DEFAULT_PRICES, **(doc.get("prices") or {})}, "plans": plans, "pack": PACK}


def unlimited(company: dict) -> bool:
    return bool(company.get("is_demo_company")) or (company.get("billing") or {}).get("plan") == "house"


async def _ledger(company_id: str, delta: int, kind: str, *, action: str | None = None, note: str = "",
                  by: str | None = None, eur: float | None = None) -> None:
    await get_db().credit_ledger.insert_one({"company_id": company_id, "delta": delta, "kind": kind, "action": action,
                                             "note": note, "by": by, "eur": eur, "created_at": datetime.now(timezone.utc)})


async def account(company_id) -> dict:
    """The company's billing block, created on first use (welcome credits) and refilled on a new month."""
    db, cid = get_db(), ObjectId(str(company_id))
    now = month()
    res = await db.companies.update_one({"_id": cid, "billing": {"$exists": False}}, {"$set": {"billing": {
        "plan": "trial", "period": now, "plan_credits": 0, "extra_credits": WELCOME_CREDITS}}})
    if res.modified_count:
        await _ledger(str(cid), WELCOME_CREDITS, "welcome")
    company = await db.companies.find_one({"_id": cid}) or {}
    b = company.get("billing") or {}
    if b and b.get("period") != now:
        allowance = (await config())["plans"].get(b.get("plan"), {}).get("credits", 0)
        res = await db.companies.update_one({"_id": cid, "billing.period": b.get("period")},
                                            {"$set": {"billing.period": now, "billing.plan_credits": allowance}})
        if res.modified_count and allowance:
            await _ledger(str(cid), allowance, "allowance", note=now)
        company = await db.companies.find_one({"_id": cid}) or {}
    return company


def balance(company: dict) -> int:
    b = company.get("billing") or {}
    return int(b.get("plan_credits", 0)) + int(b.get("extra_credits", 0))


async def require(company: dict, action: str) -> None:
    """Raise 402 before an action the company cannot pay for."""
    if unlimited(company):
        return
    price = (await config())["prices"].get(action, 0)
    if price and balance(await account(company["_id"])) < price:
        raise no_credits()


async def spend(company: dict, action: str) -> None:
    """Take the action's price after it succeeded: the monthly allowance first, then extra credits."""
    if unlimited(company):
        return
    price = (await config())["prices"].get(action, 0)
    if not price:
        return
    db = get_db()
    for _ in range(5):  # compare-and-set: a concurrent spend makes this retry with fresh numbers
        b = (await account(company["_id"])).get("billing") or {}
        p, e = int(b.get("plan_credits", 0)), int(b.get("extra_credits", 0))
        from_plan = min(p, price)
        from_extra = min(e, price - from_plan)  # a race can leave less than the price: take what is left
        res = await db.companies.update_one(
            {"_id": company["_id"], "billing.plan_credits": p, "billing.extra_credits": e},
            {"$set": {"billing.plan_credits": p - from_plan, "billing.extra_credits": e - from_extra}})
        if res.modified_count:
            await _ledger(str(company["_id"]), -(from_plan + from_extra), "usage", action=action)
            return


async def grant(company_id: str, credits: int, note: str, by: str, eur: float | None) -> None:
    await account(company_id)
    await get_db().companies.update_one({"_id": ObjectId(company_id)}, {"$inc": {"billing.extra_credits": credits}})
    await _ledger(company_id, credits, "grant", note=note, by=by, eur=eur)


async def set_plan(company_id: str, plan: str, by: str) -> None:
    """A new plan takes effect now: this month's allowance becomes the new plan's."""
    await account(company_id)
    allowance = (await config())["plans"][plan]["credits"]
    await get_db().companies.update_one({"_id": ObjectId(company_id)}, {"$set": {
        "billing.plan": plan, "billing.period": month(), "billing.plan_credits": allowance}})
    await _ledger(company_id, allowance, "plan", note=plan, by=by)
