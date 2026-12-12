from datetime import datetime, timezone
from typing import Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.core.db import get_db
from app.core.markets import require_market
from app.core.ratelimit import RateLimiter
from app.core.security import current_company, current_user, owned
from app.core.serialize import to_json
from app.models.ad import AdCopyOut, AdVariant
from app.services import agent_steps, billing_service
from app.services.ad_service import ad_facts, check_copy, fallback_copy, render_ad, tidy
from app.services.llm_service import LLMError, generate_json
from app.services.storage_service import get_storage

router = APIRouter(prefix="/ads")
_limiter = RateLimiter(30, 86400)


class AdIn(BaseModel):
    product_id: str
    country: str = Field(pattern=r"^[A-Za-z]{2}$")


class AdPatch(BaseModel):
    variants: list[AdVariant] = Field(min_length=1, max_length=3)


@router.post("")
async def make_ad(body: AdIn, user: dict = Depends(current_user), company: dict = Depends(current_company)):
    db, cid = get_db(), str(company["_id"])
    await require_market(db, cid)  # buyer-facing text needs the market
    product = await owned("products", body.product_id, cid)
    _limiter.check(cid)
    await billing_service.require(company, "ad_copy")  # fail fast, before the job starts
    job_id = await agent_steps.create_job(db, cid, "ad_copy", ["facts", "copy"])
    facts = ad_facts(company, product, body.country)

    async def run():
        await agent_steps._set_step(job_id, "facts", status="done", source="template", elapsed_ms=0)

        async def call(t):
            out = await generate_json("ad_copy", {"facts": facts}, AdCopyOut, run_type="ad_copy", company_id=cid, timeout=t)
            checked = check_copy(out, facts)
            if not checked.variants:  # every variant carried an invented number: use the template, not an empty "AI" result
                raise LLMError("all ad variants dropped by the number check")
            return checked

        copy, fell_back = await agent_steps.run_ai_step(job_id, "copy", company, call, lambda: fallback_copy(facts), action="ad_copy")
        doc = {"company_id": cid, "product_id": body.product_id, "country": facts["country"], "language": facts["buyer_language"],
               "variants": [v.model_dump() for v in copy.variants], "audience_note": copy.audience_note,
               "source": "template" if fell_back else "llm", "created_at": datetime.now(timezone.utc)}
        doc["_id"] = (await db.ads.insert_one(doc)).inserted_id
        await agent_steps.finish_job(job_id, {"ad": to_json(doc)})

    agent_steps.spawn(run(), job_id)
    return {"job_id": job_id}


@router.get("")
async def list_ads(company: dict = Depends(current_company)):
    ads = await get_db().ads.find({"company_id": str(company["_id"])}).to_list(500)
    ads.sort(key=lambda a: a["created_at"], reverse=True)
    return to_json(ads[:50])


@router.get("/{ad_id}")
async def get_ad(ad_id: str, company: dict = Depends(current_company)):
    return to_json(await owned("ads", ad_id, str(company["_id"])))


@router.patch("/{ad_id}")
async def edit_ad(ad_id: str, body: AdPatch, company: dict = Depends(current_company)):
    """The producer's own words: lengths and hashtags are cleaned, numbers are theirs to write."""
    ad = await owned("ads", ad_id, str(company["_id"]))
    variants = [v.model_dump() for v in tidy(AdCopyOut(variants=body.variants)).variants]
    await get_db().ads.update_one({"_id": ad["_id"]}, {"$set": {"variants": variants}})
    return to_json({**ad, "variants": variants})


@router.get("/{ad_id}/image")
async def ad_image(ad_id: str, variant: int = 0, format: Literal["square", "story", "landscape"] = "square",
                   company: dict = Depends(current_company)):
    """Drawn on every request: nothing is stored (the free host has no disk)."""
    cid = str(company["_id"])
    ad = await owned("ads", ad_id, cid)
    if not 0 <= variant < len(ad["variants"]):
        raise HTTPException(404, {"code": "not_found", "message_key": "errors.not_found"})
    product = await get_db().products.find_one({"_id": ObjectId(ad["product_id"]), "company_id": cid})
    photos = (product or {}).get("photos") or []
    photo = await get_storage().read(photos[0]) if photos else None
    # ~100 ms of CPU: off the event loop so job polling and other users are not held up
    png = await run_in_threadpool(render_ad, ad["variants"][variant], format, photo, company.get("name", ""), ad.get("language", "en"))
    return Response(png, media_type="image/png", headers={"Content-Disposition": f'attachment; filename="ad-{format}.png"'})


@router.delete("/{ad_id}", status_code=204)
async def delete_ad(ad_id: str, company: dict = Depends(current_company)):
    ad = await owned("ads", ad_id, str(company["_id"]))
    await get_db().ads.delete_one({"_id": ad["_id"]})
    return Response(status_code=204)
