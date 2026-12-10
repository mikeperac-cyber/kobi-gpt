from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.core.db import get_db
from app.core.security import require_admin
from app.services.contract_service import load_templates, review_status

router = APIRouter(prefix="/admin/contract-templates", dependencies=[Depends(require_admin)])


class ReviewIn(BaseModel):
    note: str = Field(min_length=1, max_length=300)


def _template(kind: str, version: int) -> dict:
    t = load_templates().get(kind)
    if not t or t["version"] != version:
        raise HTTPException(404, {"code": "not_found", "message_key": "errors.not_found"})
    return t


@router.get("")
async def list_templates():
    out = []
    for kind, t in load_templates().items():
        r = await review_status(get_db(), kind, t["version"])
        out.append({"kind": kind, "version": t["version"], "title": t["title"], "reviewed": bool(r),
                    "reviewed_at": r and r["reviewed_at"].isoformat(), "note": r and r["note"]})
    return out


@router.put("/{kind}/{version}/review")
async def mark_reviewed(kind: str, version: int, body: ReviewIn, admin: dict = Depends(require_admin)):
    _template(kind, version)
    doc = {"reviewed_by": str(admin["_id"]), "reviewed_at": datetime.now(timezone.utc), "note": body.note}
    await get_db().contract_template_reviews.update_one({"_id": f"{kind}:{version}"}, {"$set": doc}, upsert=True)
    return {"kind": kind, "version": version, "reviewed": True, "note": body.note}


@router.delete("/{kind}/{version}/review", status_code=204)
async def unmark_reviewed(kind: str, version: int):
    _template(kind, version)
    await get_db().contract_template_reviews.delete_one({"_id": f"{kind}:{version}"})
    return Response(status_code=204)
