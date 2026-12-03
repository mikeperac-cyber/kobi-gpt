from fastapi import APIRouter, Depends

from app.core.db import get_db
from app.core.security import current_company
from app.services.business_service import LOW_MARGIN_PCT, ledger_row

router = APIRouter(prefix="/business")


@router.get("/ledger")
async def ledger(company: dict = Depends(current_company)):
    docs = await get_db().products.find({"company_id": str(company["_id"])}).to_list(500)
    rows = sorted((ledger_row(d) for d in docs), key=lambda r: r["name_tr"])
    return {"rows": rows, "missing_cost": sum(r["unit_cost"] is None for r in rows),
            "low_margin": sum(r["margin_pct"] is not None and r["margin_pct"] < LOW_MARGIN_PCT for r in rows)}
