"""Lead finder agent job: queries -> search -> read contact pages -> LLM judgement checked against the page text."""
import re
from collections.abc import Iterable, Sequence

from app.core.db import get_db
from app.core.text import EMAIL_ANY
from app.core.serialize import public_product
from app.models.lead import DiscoverIn, Judged, QualifyOut, QueriesOut
from app.services import agent_steps
from app.services import lead_search_service as ls
from app.services.llm_service import generate_json
from app.services.scoring import _SECTOR_KW

STEPS = ["queries", "search", "read_sites", "qualify"]
CONTACT_PATHS = ("/contact", "/kontakt", "/impressum", "/contact-us")
MAX_CANDIDATES = 12
TEXT_CAP = 12000
JUDGE_CAP = 6000  # characters of each page the judge reads


def fallback_queries(product: dict, sector: str | None, country_name: str, buyer_type: str) -> list[str]:
    words = _SECTOR_KW.get(sector or "", [])[:3] or [product.get("name_tr", "")]
    return [f"{w} {buyer_type} {country_name}" for w in words]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().casefold()


_CONTACT = re.compile(r"https?://|www\.|\+?\d[\d\s()./-]{7,}\d", re.I)


def _has_contact(*fields: str) -> bool:
    return any(EMAIL_ANY.search(f) or _CONTACT.search(f) for f in fields)


def verify(j: Judged, text: str) -> bool:
    return bool(j.evidence.strip()) and _norm(j.evidence) in _norm(text)


def build_candidates(results: list[dict], judged: dict[str, Judged], country: str) -> list[dict]:
    out = []
    for r in results:
        j = judged.get(r["url"])
        # LLM output never carries emails, URLs or phone numbers (personal data): such a judgement is unverified
        ok = bool(j) and verify(j, r["text"]) and not _has_contact(j.company_name, j.fit_reason, j.evidence)
        if ok and not j.is_buyer:
            continue
        out.append({
            "company_name": j.company_name if ok else r["title"][:200],
            "website": f"https://{r['domain']}", "domain": r["domain"], "source_url": r["url"],
            "country": country.upper(), "buyer_type": j.buyer_type if ok else None,
            "fit_reason": j.fit_reason if ok else "", "evidence": j.evidence if ok else "", "verified": ok, "fit": j.fit if ok else None,
            "email": next(iter(ls.role_emails(r["text"], r["domain"])), ""),
            "phone": next(iter(ls.company_phones(r["text"])), ""), "lead_id": None})
    out.sort(key=lambda c: (c["verified"], c["fit"] or 0, bool(c["email"]), bool(c["phone"])),
             reverse=True)  # stable: search order otherwise
    return out[:MAX_CANDIDATES]


async def _known_domains(company_id: str) -> set[str]:
    known = set()
    async for lead in get_db().leads.find({"company_id": company_id}, {"website": 1, "email": 1}):
        known.add(ls.domain_of(lead.get("website") or ""))
        known.add((lead.get("email") or "").rpartition("@")[2].lower())
    return known - {""}


async def discover(job_id: str, company: dict, product: dict, body: DiscoverIn, ui: str, *,
                   exclude_domains: Iterable[str] = (), avoid_queries: Sequence[str] = ()) -> dict:
    """exclude_domains: companies already shown (find more, weekly search); avoid_queries: earlier queries."""
    exclude = set(exclude_domains)
    cid, pub, country = str(company["_id"]), public_product(product), body.country.upper()
    pfields = {k: pub.get(k) for k in ("name_tr", "description_tr", "material_or_ingredients", "unit")}
    sector = company.get("sector")
    base = {"queries": [], "country": country, "buyer_type": body.buyer_type, "product_id": str(product["_id"]),
            "country_name": body.country_name}

    def done(candidates, reason):
        seen = sorted(exclude | {c["domain"] for c in candidates})
        return {**base, "candidates": candidates, "reason": reason, "seen_domains": seen}

    async def skip(*steps):
        for s in steps:
            await agent_steps.skip_step(job_id, s)

    async def qcall(t):
        return (await generate_json(
            "lead_queries", {"product": pfields, "sector": sector or "", "country_code": country,
                             "country_name": body.country_name, "buyer_type": body.buyer_type,
                             "avoid_queries": list(avoid_queries)},
            QueriesOut, run_type="lead_queries", company_id=cid, timeout=t, light=True)).queries

    queries, _ = await agent_steps.run_ai_step(
        job_id, "queries", company, qcall,
        lambda: fallback_queries(product, sector, body.country_name, body.buyer_type))
    base["queries"] = queries

    async def scall(t):
        return await ls.search(queries, company_id=cid)

    results, _ = await agent_steps.run_ai_step(
        job_id, "search", company, scall, lambda: None,
        agent_steps.cache_key("lead_search", ui, product["_id"], country, body.buyer_type))
    if results is None:
        await skip("read_sites", "qualify")
        return done([], "search_unavailable")
    known = await _known_domains(cid) | exclude
    results = [r for r in results if r["domain"] not in known][:MAX_CANDIDATES]
    if not results:
        await skip("read_sites", "qualify")
        return done([], "no_results")

    async def rcall(t):
        need = [r for r in results
                if not ls.role_emails(r["text"], r["domain"]) or not ls.company_phones(r["text"])]
        urls = {r["domain"]: [f"https://{r['domain']}{p}" for p in CONTACT_PATHS] for r in need}
        pages = await ls.extract([u for us in urls.values() for u in us], company_id=cid) if urls else {}
        return [{**r, "text": (r["text"] + "\n" + "\n".join(pages.get(u, "") for u in urls.get(r["domain"], [])))
                 [:TEXT_CAP]} for r in results]

    results, _ = await agent_steps.run_ai_step(job_id, "read_sites", company, rcall, lambda: results)

    async def jcall(t):
        pages = [{"url": r["url"], "title": r["title"], "text": r["text"][:JUDGE_CAP]} for r in results]
        return await generate_json(
            "lead_qualify", {"product": pfields, "buyer_type": body.buyer_type, "ui_language": ui, "pages": pages},
            QualifyOut, run_type="lead_qualify", company_id=cid, timeout=t, light=True)

    out, _ = await agent_steps.run_ai_step(
        job_id, "qualify", company, jcall, lambda: {},
        agent_steps.cache_key("lead_qualify", ui, product["_id"], country, body.buyer_type),
        QualifyOut.model_validate, action="lead_search")
    judged = {j.url: j for j in out.candidates} if out else {}
    candidates = build_candidates(results, judged, country)
    return done(candidates, None if candidates else "no_results")
