"""Ads studio: facts for the copywriter, the number check on its output, and the template fallback (pure, no I/O)."""
import json
import re

from app.models.ad import AdCopyOut, AdVariant
from app.services.outreach_service import buyer_language

FORMATS = {"square": (1080, 1080), "story": (1080, 1920), "landscape": (1200, 628)}
_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def ad_facts(company: dict, product: dict, country: str) -> dict:
    """Everything the ad may say. Never the private price floor."""
    moq = product.get("moq")
    return {"company_name": company.get("name", ""), "city": company.get("city", ""), "sector": company.get("sector", ""),
            "certifications": company.get("certifications") or [], "founded_year": company.get("founded_year"),
            "employee_count": company.get("employee_count"), "product_name": product.get("name_tr", ""),
            "product_description": product.get("description_tr", ""), "material": product.get("material_or_ingredients", ""),
            "unit": product.get("unit", ""), "moq": f"{float(moq):g}" if moq else None,
            "buyer_language": buyer_language(country), "country": (country or "").upper()}


def _tags(tags: list[str]) -> list[str]:
    out: list[str] = []
    for t in tags:
        t = re.sub(r"[#\s]+", "", t)[:30]
        if t and t.casefold() not in {x.casefold() for x in out}:
            out.append(t)
    return out[:5]


def tidy(out: AdCopyOut) -> AdCopyOut:
    """Hashtags without '#', spaces or duplicates. Used on AI output and on the producer's own edits."""
    return out.model_copy(update={"variants": [v.model_copy(update={"hashtags": _tags(v.hashtags)}) for v in out.variants]})


def check_copy(out: AdCopyOut, facts: dict) -> AdCopyOut:
    """Drop variants that carry a number the facts do not; the audience note may carry none."""
    allowed = set(_NUM.findall(json.dumps(facts, ensure_ascii=False)))
    ok = lambda text: all(n in allowed for n in _NUM.findall(text))  # noqa: E731
    kept = [v for v in tidy(out).variants if ok(v.headline) and ok(v.body)]
    return AdCopyOut.model_construct(variants=kept, audience_note="" if re.search(r"\d", out.audience_note) else out.audience_note)


_FALLBACK = {
    "de": "Direkt vom Hersteller in {city}, Türkiye. Jetzt Angebot anfordern.",
    "en": "Direct from the manufacturer in {city}, Türkiye. Request a quote today.",
}


def fallback_copy(facts: dict) -> AdCopyOut:
    name, city = facts["product_name"], facts["city"] or "Türkiye"
    body = _FALLBACK[facts["buyer_language"]].format(city=city)
    return AdCopyOut(variants=[AdVariant(headline=name[:40], body=body[:150], cta="quote", hashtags=["MadeInTurkiye"],
                                         body_tr=f"{name}: doğrudan üreticiden ({city}, Türkiye). Teklif isteyin.")],
                     audience_note="")
