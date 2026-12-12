"""Which collections hold a company's data, and how to count or delete all of it.

Used by account deletion and the one-time cleanup scripts. tests/test_company_data.py fails when the code uses a
collection that is in none of the lists below, so a new collection is never silently left behind."""
import logging

from app.services.storage_service import get_storage

log = logging.getLogger(__name__)

# rows keyed by company_id
COMPANY_COLLECTIONS: tuple[str, ...] = (
    "products", "markets", "storefronts", "classifications", "leads", "messages", "quotes", "tasks", "notifications",
    "verifications", "money_items", "recurring_costs", "credit_ledger", "credit_requests", "ads", "finance_reviews",
    "contracts", "readiness_reports", "jobs", "agent_runs", "demo_cache",  # demo_cache: old rows only, nothing writes it now
    "lead_imports", "cash_imports",
    "saved_searches", "business_pulses",
)
# company data keyed by something else; handled below
OTHER_KEYS = {"storefront_stats": "storefront_id", "uploads": "user_id"}
# not one company's data: shared reference data, system state, or the account rows themselves
NOT_COMPANY: frozenset[str] = frozenset({
    "users", "companies", "kb_rules", "kb_incentives", "kb_hs_codes", "fx_rates", "logistics_rates", "system",
    "webhook_events", "contract_template_reviews", "billing_config",
})


async def _filters(db, company: dict) -> list[tuple[str, dict]]:
    cid = str(company["_id"])
    pids = [str(p["_id"]) async for p in db.products.find({"company_id": cid}, {"_id": 1})]
    sids = [str(s["_id"]) async for s in db.storefronts.find({"company_id": cid}, {"_id": 1})]
    out = [(c, {"company_id": cid}) for c in COMPANY_COLLECTIONS if c != "readiness_reports"]
    # old reports may carry only product_id
    out.append(("readiness_reports", {"$or": [{"company_id": cid}, {"product_id": {"$in": pids}}]}))
    out.append(("storefront_stats", {"storefront_id": {"$in": sids}}))
    return out


async def company_counts(db, company: dict) -> dict[str, int]:
    return {c: await db[c].count_documents(f) for c, f in await _filters(db, company)}


async def wipe_company(db, company: dict) -> dict[str, int]:
    """Deletes every row of the company and the company itself; returns the deleted counts per collection."""
    done = {c: (await db[c].delete_many(f)).deleted_count for c, f in await _filters(db, company)}
    await db.companies.delete_one({"_id": company["_id"]})
    return done


async def wipe_user(db, user: dict) -> int:
    """Deletes the user's uploaded files, their upload rows and the user; returns the number of uploads. Never an admin."""
    # only files recorded for this user (old PDFs, replaced photos too); a URL inside a doc proves no ownership
    if user.get("is_admin"):
        raise ValueError("refusing to delete an admin user")
    uid = str(user["_id"])
    urls = [r["url"] async for r in db.uploads.find({"user_id": uid})]
    storage = get_storage()
    for url in urls:  # a file that cannot be deleted is logged; the rows still go
        try:
            await storage.delete(url)
        except (ValueError, OSError):
            log.warning("could not delete upload %s", url, exc_info=True)
    await db.uploads.delete_many({"user_id": uid})
    await db.users.delete_one({"_id": user["_id"]})
    return len(urls)
