from app.core.db import get_db
from app.core.serialize import public_product
from app.services import agent_steps
from app.services.llm_service import generate_json
from app.services.outreach_service import buyer_language, contains_floor, floors_of, has_amount
from app.services.pdf_service import STRINGS, pitch_pdf
from app.services.storage_service import get_storage
from app.services.upload_registry import record_upload
from app.models.lead import PitchOut


def fallback_pitch(lead: dict, company: dict, product: dict, lang: str) -> dict:
    t = STRINGS["pitch"][lang]
    points = []
    if product.get("moq"):
        unit = t["units"].get(product.get("unit"), product.get("unit") or "")
        points.append(t["moq"].format(moq=f"{product['moq']:g}", unit=unit).strip())
    if company.get("certifications"):
        points.append(t["certs"].format(certs=", ".join(company["certifications"])))
    points.append(t["origin"].format(city=company.get("city") or "").lstrip(", "))
    return {"headline": product["name_tr"], "points": points, "why_you": ""}


async def make_pitch(lead: dict, company: dict, product: dict, storefront_url: str | None, ui: str) -> dict:
    cid, lang = str(company["_id"]), buyer_language(lead.get("country", ""))
    pub = public_product(product)
    pub_product = {k: pub.get(k) for k in ("name_tr", "description_tr", "material_or_ingredients", "unit", "moq")}
    pub_company = {k: company.get(k) for k in ("name", "city", "founded_year", "certifications")}
    ctx = {"buyer_language": lang, "product": pub_product, "company": pub_company,
           "lead": {k: lead.get(k) for k in ("company_name", "country", "buyer_type", "notes")}}
    floors = floors_of([product])

    def fb():
        return fallback_pitch(lead, company, product, lang)

    async def call(t):
        out = (await generate_json("lead_pitch", ctx, PitchOut, run_type="lead_pitch", company_id=cid,
                                   timeout=t)).model_dump()
        texts = [out["headline"], out["why_you"], *out["points"]]
        if any(has_amount(x) or contains_floor(x, floors) for x in texts):
            return {**fb(), "_rejected": True}
        return out

    pitch, used_fb = await agent_steps.run_ai_step(
        None, "pitch", company, call, fb,
        agent_steps.cache_key("pitch", lang, str(product["_id"]), (lead.get("email") or lead.get("company_name") or "").lower()))
    used_fb = bool(pitch.pop("_rejected", False)) or used_fb
    storage = get_storage()
    photo = next((b for b in (storage.read(u) for u in product.get("photos") or []) if b), None)
    data = pitch_pdf(pitch, {**pub_company, "contact": company.get("contact")}, {"name": product["name_tr"], **pub_product},
                     photo, storefront_url, lang, lead.get("company_name", ""))
    url = await storage.save_file(data, f"pitches/{cid}", ".pdf")
    await record_upload(get_db(), url, company["owner_id"])
    await get_db().leads.update_one({"_id": lead["_id"]}, {"$set": {
        "pitch_pdf_url": url, "pitch_product_id": str(product["_id"]), "pitch_fallback": used_fb}})
    return {"pitch_pdf_url": url, "fallback": used_fb}
