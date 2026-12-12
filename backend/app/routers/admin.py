from fastapi import APIRouter, Depends

from app.core.db import get_db
from app.core.security import require_admin
from app.core.serialize import to_json
from app.models.admin import PingOut
from app.services.llm_service import generate_json
from app.services.outreach_service import outbound_counts

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])


@router.post("/llm-test", response_model=PingOut)
async def llm_test():
    return await generate_json("admin_ping", {}, PingOut, run_type="llm_test", company_id=None)


async def _counts(db) -> dict:
    """Counts only."""
    return {
        "companies": await db.companies.count_documents({}),
        "storefronts_published": await db.storefronts.count_documents({"status": "published"}),
        "reports": await db.readiness_reports.count_documents({}),
        **await outbound_counts(db, {}),
        "rfqs": await db.leads.count_documents({"source": "rfq"}),
    }


@router.get("/stats")
async def stats():
    db = get_db()
    weekly = await db.system.find_one({"_id": "weekly_search"}) or {}
    return {**await _counts(db), "weekly_search": {"last_call_at": to_json(weekly.get("last_call_at"))}}
