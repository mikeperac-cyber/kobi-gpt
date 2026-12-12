import io

from datetime import datetime, timezone

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Response

from app.core.config import get_settings

from app.core.db import get_db
from app.core.markets import company_market, require_market
from app.core.security import current_company, current_user
from app.core.serialize import to_json
from app.models.storefront import IntakeIn, RegenIn, SiteConfig, SiteConfigIn
from app.services import billing_service
from app.services import agent_steps, analytics_service, storefront_service as sf

router = APIRouter(prefix="/storefronts")


def _err(status: int, code: str):
    return HTTPException(status, {"code": code, "message_key": f"errors.{code}"})


async def _mine(company: dict) -> dict:
    doc = await get_db().storefronts.find_one({"company_id": str(company["_id"])})  # one per company
    if not doc:
        raise _err(404, "not_found")
    return doc


@router.post("/generate")
async def generate(body: IntakeIn, user: dict = Depends(current_user), company: dict = Depends(current_company)):
    db = get_db()
    market = await require_market(db, str(company["_id"]))
    await billing_service.require(company, "storefront")  # fail fast, before the job starts
    job_id = await agent_steps.create_job(db, str(company["_id"]), "storefront",
                                          ["analysis", "adaptation", "content", "theme"])
    ui = user.get("ui_language", "tr")

    async def run():
        products = await db.products.find({"company_id": str(company["_id"])}).to_list(50)
        cfg = await sf.generate_site_config(job_id, company, products, body, ui, market)
        doc = await sf.save_generated(db, company, cfg, market)
        await agent_steps.finish_job(job_id, {"storefront_id": str(doc["_id"]), "slug": doc["slug"]})

    agent_steps.spawn(run(), job_id)
    return {"job_id": job_id}


@router.get("/mine")
async def get_mine(company: dict = Depends(current_company)):
    doc = await _mine(company)
    if doc.get("status") == "published" and "live_config" not in doc:  # published before drafts existed: freeze it now
        doc["live_config"] = doc["site_config"]
        await get_db().storefronts.update_one({"_id": doc["_id"]}, {"$set": {"live_config": doc["live_config"]}})
    cfg = SiteConfig.model_validate(doc["site_config"])
    sf.refresh_checks(cfg)  # stored docs from before the checklist have no blockers
    market = await company_market(get_db(), str(company["_id"]))
    # the page stays as it is until regenerated; the editor asks for that when the market moved
    unpublished = doc.get("status") == "published" and doc["live_config"] != doc["site_config"]
    return to_json({**{k: v for k, v in doc.items() if k != "live_config"}, "site_config": cfg.model_dump(),
                    "market": market, "needs_regen": bool(market) and doc.get("country") != market,
                    "has_unpublished": unpublished})


@router.get("/mine/analytics")
async def analytics(company: dict = Depends(current_company)):
    doc = await _mine(company)
    return {"weeks": await analytics_service.weekly(get_db(), str(doc["_id"]), str(company["_id"]))}


@router.put("/mine")
async def put_mine(body: SiteConfigIn, company: dict = Depends(current_company)):
    doc = await _mine(company)
    slug = sf.slugify_tr(body.slug)
    if slug != doc["slug"] and await get_db().storefronts.find_one({"slug": slug, "_id": {"$ne": doc["_id"]}}):
        raise _err(409, "slug_taken")
    cfg = body.site_config.model_copy(update={"template": body.template})
    sf.refresh_checks(cfg)  # never trust the client's lists
    patch = {"site_config": cfg.model_dump(), "template": body.template, "slug": slug,
             "updated_at": datetime.now(timezone.utc)}
    await get_db().storefronts.update_one({"_id": doc["_id"]}, {"$set": patch})
    return to_json({**doc, **patch})


@router.post("/mine/regenerate-section")
async def regenerate(body: RegenIn, user: dict = Depends(current_user), company: dict = Depends(current_company)):
    db, doc = get_db(), await _mine(company)
    await require_market(db, str(company["_id"]))
    cfg = SiteConfig.model_validate(doc["site_config"])
    if body.lang == "local" and cfg.local is None:  # English-language market: nothing to rewrite
        raise _err(422, "validation")
    sf.refresh_checks(cfg)  # stored docs from before the checklist have no blockers
    products = await db.products.find({"company_id": str(company["_id"])}).to_list(50)
    section, fallback, source = await sf.regenerate_section(company, products, cfg, body.section, body.lang,
                                                    body.instruction, user.get("ui_language", "tr"))
    if not fallback:
        data = cfg.model_dump()
        data[body.lang][body.section] = section
        cfg = SiteConfig.model_validate(data)
        sf.refresh_checks(cfg)
        if body.section == "products":  # model output: same Turkish-name guard as full generation
            sf.drop_untranslated_names(cfg, products, (body.lang,))
            section = [b.model_dump(mode="json") for b in getattr(cfg, body.lang).products]
        await db.storefronts.update_one({"_id": doc["_id"]}, {"$set": {"site_config": cfg.model_dump()}})
    return {"section": section, "fallback": fallback, "source": source, "missing": cfg.missing, "blockers": cfg.blockers}


async def _set_status(company: dict, status: str, stamp: str) -> dict:
    doc = await _mine(company)
    now = datetime.now(timezone.utc)
    patch = {"status": status, stamp: now}
    if status == "published":  # buyers see this copy; later edits and regenerations stay a draft until republished
        patch["live_config"] = doc["site_config"]
    await get_db().storefronts.update_one({"_id": doc["_id"]}, {"$set": patch})
    if status == "published" and not doc.get("first_published_at"):  # set once, survives republish
        await get_db().storefronts.update_one({"_id": doc["_id"]}, {"$set": {"first_published_at": now}})
        patch["first_published_at"] = now
    return to_json({**doc, **patch})


@router.post("/mine/publish")
async def publish(company: dict = Depends(current_company)):
    await require_market(get_db(), str(company["_id"]))
    blockers = sf.publish_blockers(SiteConfig.model_validate((await _mine(company))["site_config"]))
    if blockers:
        raise HTTPException(422, {"code": "publish_blocked", "message_key": "errors.publish_blocked",
                                  "blockers": blockers})
    return await _set_status(company, "published", "published_at")


@router.post("/mine/unpublish")
async def unpublish(company: dict = Depends(current_company)):
    return await _set_status(company, "draft", "unpublished_at")


def _public_url(doc: dict) -> str:
    return f"{get_settings().frontend_origin}/s/{doc['slug']}"


@router.get("/mine/qr-url")
async def qr_url(company: dict = Depends(current_company)):
    return {"url": _public_url(await _mine(company))}


@router.get("/mine/qr.png")
async def qr_png(company: dict = Depends(current_company)):
    doc = await _mine(company)
    buf = io.BytesIO()
    qrcode.make(_public_url(doc)).save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png")


@router.get("/mine/impressum-checklist")
async def impressum_checklist(company: dict = Depends(current_company)):
    c = company.get("contact") or {}
    have = {"name": company.get("name"), "address": company.get("city"), "phone": c.get("phone"),
            "email": c.get("email"), "representative": None, "register": None}  # not collected yet: always to-check
    return [{"field": k, "present": bool(v)} for k, v in have.items()]
