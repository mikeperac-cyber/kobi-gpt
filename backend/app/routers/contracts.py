import math
from datetime import date, datetime, timezone
from typing import Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator

from app.core.clock import tr_today
from app.core.db import get_db
from app.core.ratelimit import RateLimiter
from app.core.security import current_company, owned
from app.core.serialize import to_json
from app.models.contract import TermsOut
from app.models.message import OUTGOING
from app.services import agent_steps, billing_service
from app.services.contract_service import check, clean_terms, fields_from_records, load_templates, passed, review_status, template
from app.services.llm_service import LLMError, generate_json
from app.core.markets import market_language, text_language
from app.services.pdf_service import STRINGS, contract_pdf

router = APIRouter(prefix="/contracts")
_limiter = RateLimiter(30, 86400)
Value = str | int | float | None


class ContractIn(BaseModel):
    kind: Literal["sales_contract", "nda"]
    lead_id: str
    quote_id: str | None = None
    notes: str = Field(default="", max_length=2000)


POSITIVE, WHOLE = {"quantity", "unit_price", "total"}, {"delivery_weeks", "term_years"}


class ContractPatch(BaseModel):
    fields: dict[str, Value] = Field(max_length=40)

    @field_validator("fields", mode="before")
    @classmethod
    def typed(cls, f):
        """Each field keeps its type, so a stored value can always be checked and printed."""
        if not isinstance(f, dict):
            return f  # pydantic reports the wrong type
        out = {}
        for k, v in f.items():
            if isinstance(v, bool):
                raise ValueError(k)
            if k == "contract_date" and v is not None:
                date.fromisoformat(str(v))  # ValueError → 422
            elif k in POSITIVE | WHOLE | {"freight"} and v is not None:
                if not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 or (v == 0 and k != "freight"):
                    raise ValueError(k)
                if k in WHOLE:
                    if not float(v).is_integer():
                        raise ValueError(k)
                    v = int(v)
            elif k not in POSITIVE | WHOLE | {"freight", "contract_date"} and not isinstance(v, (str, type(None))):
                raise ValueError(k)
            out[k] = v
        return out


def _err(status: int, code: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message_key": f"errors.{code}"})


async def _find(coll: str, id_: str | None, cid: str) -> dict:
    """A record the contract points to; a deleted one gives {} so the checks fail visibly instead of a 500."""
    try:
        return (id_ and await get_db()[coll].find_one({"_id": ObjectId(id_), "company_id": cid})) or {}
    except InvalidId:
        return {}


async def _context(doc: dict, company: dict) -> tuple[dict, dict | None]:
    cid = str(company["_id"])
    quote = await _find("quotes", doc.get("quote_id"), cid) if doc["kind"] == "sales_contract" else None
    return await _find("leads", doc["lead_id"], cid), quote


async def _checks(doc: dict, company: dict) -> list[dict]:
    """A final contract keeps the checks it passed with; later changes to the quote or buyer never block a signed document."""
    if doc.get("status") == "final" and doc.get("final_checks"):
        return doc["final_checks"]
    lead, quote = await _context(doc, company)
    return check(doc["kind"], doc["fields"], company, lead, quote, tr_today())


async def _out(doc: dict, company: dict) -> dict:
    return {**{k: v for k, v in to_json(doc).items() if k != "final_checks"}, "checks": await _checks(doc, company),
            "template_reviewed": bool(await review_status(get_db(), doc["kind"], doc["template_version"]))}


@router.post("")
async def create_contract(body: ContractIn, company: dict = Depends(current_company)):
    db, cid, today = get_db(), str(company["_id"]), tr_today()
    lead = await owned("leads", body.lead_id, cid)
    if lead.get("status") == "do_not_contact":
        raise _err(409, "do_not_contact")
    quote = product = None
    if body.kind == "sales_contract":
        if not body.quote_id:
            raise _err(409, "quote_not_approved")
        quote = await owned("quotes", body.quote_id, cid)
        if quote.get("lead_id") != body.lead_id:
            raise _err(404, "not_found")
        if quote.get("status") not in OUTGOING:
            raise _err(409, "quote_not_approved")
        product = await _find("products", quote.get("product_id"), cid)
    notes = body.notes.strip()
    if notes:  # reading notes is the only AI step and the only thing that costs credits
        _limiter.check(cid)
        await billing_service.require(company, "document_draft")
    job_id = await agent_steps.create_job(db, cid, "document_draft", ["fields", "terms", "checks"])
    t = load_templates()[body.kind]

    async def run():
        fields = fields_from_records(body.kind, company, lead, quote, product, today)  # price_floor is never read
        await agent_steps._set_step(job_id, "fields", status="done", source="template", elapsed_ms=0)
        source = "records"
        if notes:
            async def call(timeout):
                out = await generate_json("contract_terms", {"kind": body.kind, "notes": notes}, TermsOut,
                                          run_type="document_draft", company_id=cid, timeout=timeout)
                terms = {k: v for k, v in clean_terms(out, notes).items() if k in t["fields"]}
                if not terms:  # nothing usable: no charge for an empty answer
                    raise LLMError("no terms survived the notes check")
                return terms

            terms, fell_back = await agent_steps.run_ai_step(job_id, "terms", company, call, dict, action="document_draft")
            fields.update(terms)
            source = "records" if fell_back else "llm"
        else:
            await agent_steps.skip_step(job_id, "terms")
        await agent_steps._set_step(job_id, "checks", status="done", source="template", elapsed_ms=0)
        doc = {"company_id": cid, "lead_id": body.lead_id, "quote_id": body.quote_id if quote else None, "kind": body.kind,
               "template_version": t["version"], "fields": fields, "langs": ["tr", text_language(market_language(lead.get("country")), STRINGS["contract"])],
               "status": "draft", "source": source, "notes": notes, "created_at": datetime.now(timezone.utc), "final_at": None}
        doc["_id"] = (await db.contracts.insert_one(doc)).inserted_id
        await agent_steps.finish_job(job_id, {"contract": await _out(doc, company)})

    agent_steps.spawn(run(), job_id)
    return {"job_id": job_id}


@router.get("")
async def list_contracts(lead_id: str | None = None, company: dict = Depends(current_company)):
    q = {"company_id": str(company["_id"]), **({"lead_id": lead_id} if lead_id else {})}
    docs = await get_db().contracts.find(q).to_list(500)
    docs.sort(key=lambda d: d["created_at"], reverse=True)
    return [{k: v for k, v in d.items() if k in ("id", "lead_id", "quote_id", "kind", "status", "created_at", "final_at")}
            for d in to_json(docs)]


@router.get("/{contract_id}")
async def get_contract(contract_id: str, company: dict = Depends(current_company)):
    return await _out(await owned("contracts", contract_id, str(company["_id"])), company)


@router.patch("/{contract_id}")
async def edit_contract(contract_id: str, body: ContractPatch, company: dict = Depends(current_company)):
    doc = await owned("contracts", contract_id, str(company["_id"]))
    if doc["status"] == "final":
        raise _err(409, "contract_final")
    allowed = set(load_templates()[doc["kind"]]["fields"])
    upd = {k: (v.strip()[:300] if isinstance(v, str) else v) for k, v in body.fields.items() if k in allowed}
    fields = {**doc["fields"], **upd}
    await get_db().contracts.update_one({"_id": doc["_id"]}, {"$set": {"fields": fields}})
    return await _out({**doc, "fields": fields}, company)


async def _passing(contract_id: str, company: dict) -> tuple[dict, list[dict]]:
    doc = await owned("contracts", contract_id, str(company["_id"]))
    checks = await _checks(doc, company)
    if not passed(checks):
        raise _err(409, "checks_failed")
    return doc, checks


@router.post("/{contract_id}/final")
async def finalize(contract_id: str, company: dict = Depends(current_company)):
    doc, checks = await _passing(contract_id, company)
    if doc["status"] != "final":
        doc = {**doc, "status": "final", "final_at": datetime.now(timezone.utc), "final_checks": checks}
        await get_db().contracts.update_one({"_id": doc["_id"]}, {"$set": {k: doc[k] for k in ("status", "final_at", "final_checks")}})
    return await _out(doc, company)


@router.get("/{contract_id}/pdf")
async def contract_file(contract_id: str, company: dict = Depends(current_company)):
    doc, _ = await _passing(contract_id, company)
    t = template(doc["kind"], doc["template_version"])
    reviewed = bool(await review_status(get_db(), doc["kind"], t["version"]))
    pdf = contract_pdf(t, doc["fields"], tuple(doc["langs"]), doc["status"] == "final", reviewed)
    name = f'{STRINGS["contract"]["tr"]["file"][doc["kind"]]}-{doc["fields"].get("contract_date", "")}.pdf'
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.delete("/{contract_id}", status_code=204)
async def delete_contract(contract_id: str, company: dict = Depends(current_company)):
    doc = await owned("contracts", contract_id, str(company["_id"]))
    await get_db().contracts.delete_one({"_id": doc["_id"]})
    return Response(status_code=204)
