"""Owner-only business numbers (product ledger margins; never feed them into buyer output or prompts) and the business profile."""
import re
from datetime import datetime, timedelta, timezone

from app.models.business import PROFILE_VERSION, BusinessProfileIn, PulseOut
from app.models.message import OUTGOING

LOW_MARGIN_PCT = 15.0
STAGES = ["lead", "negotiating", "active", "loyal"]
_STAGE_OF = {"new": "lead", "draft_ready": "lead", "sent": "lead", "replied": "lead", "quoted": "negotiating"}


def crm_stage(lead: dict) -> str:
    """Pipeline stage derived from the lead status; lost / do_not_contact are "closed" even when flagged loyal."""
    if lead.get("status") == "won":
        return "loyal" if lead.get("loyal") else "active"
    return _STAGE_OF.get(lead.get("status"), "closed")


def margin_pct(price: float | None, cost: float | None) -> float | None:
    if not price or not cost or price <= 0 or cost <= 0:
        return None
    return round(100 * (price - cost) / price, 1)


def ledger_row(p: dict) -> dict:
    cost, lst, floor = p.get("unit_cost"), p.get("list_price"), p.get("price_floor")
    return {"id": str(p["_id"]), "name_tr": p["name_tr"], "unit": p.get("unit"), "moq": p.get("moq"),
            "currency": p.get("price_floor_currency", "EUR"), "unit_cost": cost, "list_price": lst,
            "price_floor": floor, "margin_pct": margin_pct(lst, cost), "floor_margin_pct": margin_pct(floor, cost),
            "below_floor": bool(lst and floor and lst < floor)}


def empty_profile() -> dict:
    return BusinessProfileIn().model_dump() | {"version": PROFILE_VERSION, "updated_at": None}


def read_profile(company: dict) -> dict:
    return empty_profile() | (company.get("profile") or {})  # older or missing docs read as defaults


def profile_context(company: dict, products: list[dict], ui_language: str) -> dict:
    """Prompt-safe facts only: no private prices."""
    keys = ("name", "city", "sector", "description_tr", "founded_year", "employee_count", "certifications", "min_order_note")
    pk = ("name_tr", "description_tr", "material_or_ingredients", "unit", "moq")
    return {"company": {k: company.get(k) for k in keys}, "products": [{k: p.get(k) for k in pk} for p in products],
            "ui_language": ui_language}


def fallback_profile(company: dict, products: list[dict], country_code: str | None, ui_language: str) -> dict:
    tr = ui_language == "tr"
    props = [f"{c} sertifikalı üretim" if tr else f"{c} certified production" for c in company.get("certifications") or []]
    if company.get("founded_year"):
        y = company["founded_year"]
        props.append(f"{y} yılından beri üretim" if tr else f"Producing since {y}")
    return {"brand_voice": "Samimi, güvenilir ve net bir dil." if tr else "A warm, reliable and clear tone.",
            "icp": [{"name": ((f"{country_code} ithalatçıları" if tr else f"{country_code} importers") if country_code
                              else ("İthalatçılar" if tr else "Importers")),
                     "countries": [country_code] if country_code else [], "buyer_type": "importer", "needs": ""}],
            "value_propositions": props[:5], "competitive_advantages": []}


ACTION_LINKS = ("/leads", "/approvals", "/products", "/pipeline", "/command-center", "/compliance", "/storefront")
_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _in_window(dt, start: datetime, end: datetime) -> bool:
    return bool(dt) and start <= (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)) < end


async def compute_pulse_metrics(db, company_id: str, now: datetime) -> dict:
    """Integer counts only, so check_narrative can match every number the LLM writes."""
    w1, w2, own = now - timedelta(days=7), now - timedelta(days=14), {"company_id": company_id}
    leads = await db.leads.find(own, {"status": 1, "loyal": 1, "source": 1, "created_at": 1, "won_at": 1}).to_list(5000)
    stages = dict.fromkeys(STAGES, 0)
    for lead in leads:
        if (st := crm_stage(lead)) != "closed":
            stages[st] += 1
    rows = [ledger_row(p) for p in await db.products.find(own).to_list(500)]
    return {
        **{f"stage_{k}": v for k, v in stages.items()},
        "new_leads_7d": sum(_in_window(d.get("created_at"), w1, now) for d in leads),
        "new_leads_prev_7d": sum(_in_window(d.get("created_at"), w2, w1) for d in leads),
        "rfqs_7d": sum(d.get("source") == "rfq" and _in_window(d.get("created_at"), w1, now) for d in leads),
        "messages_sent_7d": sum(_in_window(m.get("approved_at"), w1, now) for m in await db.messages.find(
            {**own, "status": {"$in": list(OUTGOING)}}, {"approved_at": 1}).to_list(5000)),
        "pending_approvals": await db.messages.count_documents({**own, "status": "draft"})
                             + await db.quotes.count_documents({**own, "status": "draft"}),
        "quotes_open": await db.quotes.count_documents({**own, "status": {"$in": list(OUTGOING)}}),
        "won_7d": sum(_in_window(d.get("won_at"), w1, now) for d in leads),
        "products_total": len(rows),
        "products_missing_cost": sum(r["unit_cost"] is None for r in rows),
        "products_low_margin": sum(r["margin_pct"] is not None and r["margin_pct"] < LOW_MARGIN_PCT for r in rows),
    }


def check_narrative(out: PulseOut, metrics: dict) -> PulseOut:
    """Drop anything the metrics do not back: unknown metric keys, off-list links, numbers that are not a metric value."""
    allowed = {str(v) for v in metrics.values()} | {"7"}  # "7" = the window length ("son 7 gün")
    ok = lambda text: all(n in allowed for n in _NUM.findall(text))  # noqa: E731
    return PulseOut(headline=out.headline if ok(out.headline) else "",
                    highlights=[h for h in out.highlights if h.metric in metrics and ok(h.text)],
                    actions=[a for a in out.actions if a.link in ACTION_LINKS and ok(a.text)])


def fallback_pulse(metrics: dict, ui_language: str) -> PulseOut:
    tr = ui_language == "tr"
    hl = [(m, c, tr_t, en_t) for m, c, tr_t, en_t in [
        ("pending_approvals", metrics["pending_approvals"] > 0,
         f"{metrics['pending_approvals']} taslak onayınızı bekliyor", f"{metrics['pending_approvals']} drafts await your approval"),
        ("new_leads_7d", metrics["new_leads_7d"] > 0,
         f"Bu hafta {metrics['new_leads_7d']} yeni alıcı adayı eklendi", f"{metrics['new_leads_7d']} new leads this week"),
        ("won_7d", metrics["won_7d"] > 0,
         f"Bu hafta {metrics['won_7d']} satış gerçekleşti", f"{metrics['won_7d']} deals won this week"),
        ("products_missing_cost", metrics["products_missing_cost"] > 0,
         f"{metrics['products_missing_cost']} ürünün birim maliyeti girilmemiş", f"{metrics['products_missing_cost']} products have no unit cost"),
    ] if c]
    acts = [(a, tr_t, en_t) for a, c, tr_t, en_t in [
        ("/approvals", metrics["pending_approvals"] > 0, "Bekleyen taslakları gözden geçirin", "Review the pending drafts"),
        ("/products", metrics["products_missing_cost"] > 0, "Ürün maliyetlerini girin", "Enter your product costs"),
        ("/leads", metrics["stage_lead"] == 0, "Yeni alıcı adayı bulun", "Find new leads"),
    ] if c]
    return PulseOut(headline="Haftalık işletme özetiniz hazır" if tr else "Your weekly business summary is ready",
                    highlights=[{"metric": m, "text": t if tr else e} for m, _, t, e in hl],
                    actions=[{"link": a, "text": t if tr else e} for a, t, e in acts])
