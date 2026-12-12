from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError

from app.core.db import get_db
from app.core.markets import company_market, set_market
from app.core.security import current_company, current_user
from app.core.serialize import owner_product, to_json
from app.services.upload_registry import require_owned
from app.models.company import CompanyIn
from app.models.onboarding_draft import OnboardingDraftIn, OnboardingDraftOut, clean
from app.services import agent_steps
from app.services.llm_service import generate_json
from app.services.storage_service import get_storage
from app.models.product import MarketSet, OnboardingIn

router = APIRouter()


@router.post("/onboarding/draft")
async def onboarding_draft(body: OnboardingDraftIn, user: dict = Depends(current_user)):
    """First setup: the producer's own words (and optional photos) -> a company + product draft they then check.
    An empty draft when the model fails (never an error): the producer simply fills the forms."""
    await require_owned(get_db(), body.photos, str(user["_id"]))
    images = [b for u in body.photos if (b := await get_storage().read(u))]
    ctx = {"ui_language": user.get("ui_language", "tr"), "text": body.text.strip()}

    async def call(t):
        return clean(await generate_json("onboarding_draft", ctx, OnboardingDraftOut, run_type="onboarding_draft",
                                         company_id=None, images=images, timeout=t))

    draft, fb = await agent_steps.run_ai_step(None, "onboarding_draft", {}, call, OnboardingDraftOut)
    return {"draft": draft.model_dump(), "source": "template" if fb else "llm"}


@router.post("/onboarding", status_code=201)
async def onboarding(body: OnboardingIn, user: dict = Depends(current_user)):
    db, owner, now = get_db(), str(user["_id"]), datetime.now(timezone.utc)
    await require_owned(db, [*body.product.photos, body.company.logo_url], owner)
    company = {**body.company.model_dump(), "owner_id": owner, "created_at": now}
    try:  # unique owner_id index makes this race-safe
        company["_id"] = (await db.companies.insert_one(company)).inserted_id
    except DuplicateKeyError:
        raise HTTPException(409, {"code": "company_exists", "message_key": "errors.company_exists"}) from None
    cid = str(company["_id"])
    product = {**body.product.model_dump(), "company_id": cid, "hs_code_confirmed": None, "created_at": now}
    product["_id"] = (await db.products.insert_one(product)).inserted_id
    await db.markets.insert_one({"company_id": cid, "country_code": body.market.country_code,
                                 "languages": ["de", "en"], "status": "active"})
    return {"company": to_json(company), "product": owner_product(product),
            "market": {"country_code": body.market.country_code}}


@router.get("/market")
async def get_market(company: dict = Depends(current_company)):
    return {"country_code": await company_market(get_db(), str(company["_id"]))}


@router.put("/market")
async def put_market(body: MarketSet, company: dict = Depends(current_company)):
    await set_market(get_db(), str(company["_id"]), body.country_code)
    return {"country_code": body.country_code}


@router.get("/company")
async def get_company(company: dict = Depends(current_company)):
    return to_json(company)


@router.put("/company")
async def put_company(body: CompanyIn, company: dict = Depends(current_company)):
    await require_owned(get_db(), [body.logo_url], company["owner_id"])
    await get_db().companies.update_one({"_id": company["_id"]}, {"$set": body.model_dump()})
    return to_json({**company, **body.model_dump()})
