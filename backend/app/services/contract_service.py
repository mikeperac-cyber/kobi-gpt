"""Contract drafter: legal text only from fixed, versioned templates; records fill the fields; a deterministic check gates the PDF."""
import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

from app.core.text import tr_fold
from app.models.contract import TermsOut

_FILE = Path(__file__).resolve().parent.parent / "seed" / "data" / "contract_templates.json"


@lru_cache
def _data() -> dict:
    return json.loads(_FILE.read_text(encoding="utf-8"))


def load_templates() -> dict[str, dict]:
    """Latest version of each template, keyed by kind."""
    out: dict[str, dict] = {}
    for t in _data()["templates"]:
        if t["kind"] not in out or t["version"] > out[t["kind"]]["version"]:
            out[t["kind"]] = t
    return out


def template(kind: str, version: int) -> dict:
    """The exact version a contract was made with, so a later template change never alters it."""
    return next((t for t in _data()["templates"] if t["kind"] == kind and t["version"] == version), load_templates()[kind])


def load_choices() -> dict[str, dict]:
    return _data()["choices"]


async def review_status(db, kind: str, version: int) -> dict | None:
    return await db.contract_template_reviews.find_one({"_id": f"{kind}:{version}"})


INCOTERMS = ("EXW", "FCA", "FOB", "CIF", "DAP")
REQUIRED = {"sales_contract": None, "nda": {"contract_date", "seller_name", "seller_city", "buyer_name", "buyer_country", "term_years",
                                            "governing_law", "forum"}}  # None = every field; an empty NDA purpose uses the template's default


def fields_from_records(kind: str, company: dict, lead: dict, quote: dict | None, product: dict | None, today: date) -> dict:
    f = {"contract_date": today.isoformat(), "seller_name": company.get("name", ""), "seller_city": company.get("city") or "",
         "buyer_name": lead.get("company_name", ""), "buyer_country": lead.get("country") or "", "governing_law": "cisg_tr", "forum": "istac"}
    if kind == "nda":  # the CISG covers sales of goods only
        return {**f, "governing_law": "tr", "purpose": "", "term_years": 2}
    q, p = quote or {}, product or {}
    return {**f, "product_name": p.get("name_tr", ""), "hs_code": p.get("hs_code_confirmed") or "", "quantity": q.get("quantity"),
            "unit": q.get("unit") or p.get("unit") or "", "unit_price": q.get("unit_price"), "currency": q.get("currency", ""),
            "freight": quote_freight(q), "total": _total(q.get("quantity"), q.get("unit_price"), quote_freight(q)), "incoterm": q.get("incoterm", ""), "incoterm_place": "",
            "payment_terms": q.get("payment_terms", ""), "delivery_weeks": None}


def _num(v) -> float | None:
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def _total(q, p, freight=0) -> float | None:
    q, p, fr = _num(q), _num(p), _num(freight)
    return None if q is None or p is None or fr is None else round(q * p + fr, 2)


def quote_freight(q: dict) -> float:
    """Freight and insurance the seller carries under CIF/DAP: the quote's total above quantity × unit price."""
    goods = _total(q.get("quantity"), q.get("unit_price"))
    return round(max(_num(q.get("total")) - goods, 0), 2) if goods is not None and _num(q.get("total")) is not None else 0.0


def clean_terms(out: TermsOut, notes: str) -> dict:
    """Keep only what the notes back: numbers written in them, a place named in them, a purpose without digits."""
    terms = {k: v for k, v in out.model_dump().items() if v is not None}
    folded = tr_fold(notes)
    for k, units in (("delivery_weeks", "hafta|week|wk|woche"), ("term_years", "yil|year|jahr")):  # the number must sit next to its unit
        if k in terms and not re.search(rf"(?<![\d.,]){terms[k]}\s*({units})", folded):
            del terms[k]
    place = tr_fold(terms.get("incoterm_place", "").strip())
    if "incoterm_place" in terms and not (place and re.search(rf"(?<!\w){re.escape(place)}(?!\w)", folded)):
        del terms["incoterm_place"]
    if "purpose" in terms and re.search(r"\d", terms["purpose"]):
        del terms["purpose"]
    return terms


def _row(code: str, ok: bool, field: str | None = None) -> dict:
    return {"code": code, "ok": bool(ok), "field": field}


def _int_in(v, lo: int, hi: int) -> bool:
    n = _num(v)
    return n is not None and n.is_integer() and lo <= n <= hi


def check(kind: str, fields: dict, company: dict, lead: dict, quote: dict | None, today: date) -> list[dict]:
    t, choices = load_templates()[kind], load_choices()
    required = REQUIRED[kind] or set(t["fields"])
    missing = [f for f in t["fields"] if f in required and fields.get(f) in (None, "")]
    out = [_row("required", False, f) for f in missing] or [_row("required", True)]
    out += [_row("seller_matches", fields.get("seller_name") == company.get("name")),
            _row("buyer_matches", fields.get("buyer_name") == lead.get("company_name")),
            _row("governing_law_known", fields.get("governing_law") in (choices["governing_law"] if kind == "sales_contract" else ("tr",))),
            _row("forum_known", fields.get("forum") in choices["forum"])]
    if kind == "sales_contract":
        total = _num(fields.get("total"))
        q = quote or {}
        same = lambda k: _num(fields.get(k)) is not None and _num(fields.get(k)) == _num(q.get(k))  # noqa: E731
        out += [_row("total_matches", total is not None and _total(fields.get("quantity"), fields.get("unit_price"), fields.get("freight")) == round(total, 2)),
                _row("quote_matches", bool(quote) and same("quantity") and same("unit_price") and fields.get("currency") == q.get("currency")
                     and _num(fields.get("freight")) == quote_freight(q)),
                _row("quote_valid", bool(quote) and quote.get("valid_until", "") >= today.isoformat()),
                _row("incoterm_known", fields.get("incoterm") in INCOTERMS),
                _row("payment_terms_known", fields.get("payment_terms") in choices["payment_terms"]),
                _row("delivery_range", _int_in(fields.get("delivery_weeks"), 1, 52))]
    else:
        out.append(_row("term_range", _int_in(fields.get("term_years"), 1, 10)))
    return out


def passed(checks: list[dict]) -> bool:
    return all(c["ok"] for c in checks)
