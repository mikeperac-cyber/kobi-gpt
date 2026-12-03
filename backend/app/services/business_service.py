"""Owner-only business numbers (product ledger margins; never feed them into buyer output or prompts) and the business profile."""
from app.models.business import PROFILE_VERSION, BusinessProfileIn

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


def fallback_profile(company: dict, products: list[dict], country_code: str, ui_language: str) -> dict:
    tr = ui_language == "tr"
    props = [f"{c} sertifikalı üretim" if tr else f"{c} certified production" for c in company.get("certifications") or []]
    if company.get("founded_year"):
        y = company["founded_year"]
        props.append(f"{y}'ten beri üretim" if tr else f"Producing since {y}")
    return {"brand_voice": "Samimi, güvenilir ve net bir dil." if tr else "A warm, reliable and clear tone.",
            "icp": [{"name": f"{country_code} ithalatçıları" if tr else f"{country_code} importers",
                     "countries": [country_code], "buyer_type": "importer", "needs": ""}],
            "value_propositions": props[:5], "competitive_advantages": []}
