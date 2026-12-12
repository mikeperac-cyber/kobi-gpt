"""Ads studio: facts for the copywriter, the number check on its output, the template fallback and the ad image (pure, no I/O)."""
import io
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.models.ad import AdCopyOut, AdVariant
from app.core.markets import market_language, text_language
from app.services.outreach_service import has_amount

FORMATS = {"square": (1080, 1080), "story": (1080, 1920), "landscape": (1200, 628)}
_NUM = re.compile(r"\d+(?:[.,]\d+)?")
_PROMO = re.compile(r"sale|rabatt|indirim|discount|deal|kampanya|aktion|black\s*friday|\d+\s*off", re.I)
FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"
DEEP, ACCENT, PALE, WHITE = (15, 61, 62), (232, 131, 58), (207, 227, 225), (255, 255, 255)
CTA_LABELS = {
    "de": {"quote": "Angebot anfordern", "catalog": "Katalog ansehen", "sample": "Muster anfragen", "visit": "Shop besuchen"},
    "en": {"quote": "Request a quote", "catalog": "See the catalogue", "sample": "Request a sample", "visit": "Visit our shop"},
    "tr": {"quote": "Teklif isteyin", "catalog": "Kataloğu görün", "sample": "Numune isteyin", "visit": "Vitrini ziyaret edin"},
}


def _plain(n) -> str:
    """1000000.0 -> "1000000" (not "1e+06"), 2.5 -> "2.5"."""
    n = float(n)
    return str(int(n)) if n.is_integer() else str(n)


def ad_facts(company: dict, product: dict, country: str) -> dict:
    """Everything the ad may say. Never the private price floor."""
    moq = product.get("moq")
    return {"company_name": company.get("name", ""), "city": company.get("city", ""), "sector": company.get("sector", ""),
            "certifications": company.get("certifications") or [], "founded_year": company.get("founded_year"),
            "employee_count": company.get("employee_count"), "product_name": product.get("name_tr", ""),
            "product_description": product.get("description_tr", ""), "material": product.get("material_or_ingredients", ""),
            "unit": product.get("unit", ""), "moq": _plain(moq) if moq else None,
            "buyer_language": market_language(country), "country": (country or "").upper()}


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
    """Drop variants that carry a number the facts do not, or any price or discount (even with a number that is a fact);
    drop such hashtags. The audience note may carry no number."""
    allowed = set(_NUM.findall(json.dumps(facts, ensure_ascii=False)))
    ok = lambda text: all(n in allowed for n in _NUM.findall(text)) and not has_amount(text)  # noqa: E731
    kept = [v.model_copy(update={"hashtags": [t for t in v.hashtags if ok(t) and not _PROMO.search(t)]})
            for v in tidy(out).variants if ok(v.headline) and ok(v.body)]
    return AdCopyOut.model_construct(variants=kept, audience_note="" if re.search(r"\d", out.audience_note) else out.audience_note)


_FALLBACK = {
    "de": "Direkt vom Hersteller in {city}, Türkiye. Jetzt Angebot anfordern.",
    "en": "Direct from the manufacturer in {city}, Türkiye. Request a quote today.",
}


def fallback_copy(facts: dict) -> AdCopyOut:
    name, city = facts["product_name"], facts["city"] or "Türkiye"
    body = _FALLBACK[text_language(facts["buyer_language"], _FALLBACK)].format(city=city)
    return AdCopyOut(variants=[AdVariant(headline=name[:40], body=body[:150], cta="quote", hashtags=["MadeInTurkiye"],
                                         body_tr=f"{name}: doğrudan üreticiden ({city}, Türkiye). Teklif isteyin.")],
                     audience_note="")


def _font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / ("NotoSans-Bold.ttf" if bold else "NotoSans-Regular.ttf")), size)


def _cut(text: str, font, max_width: int) -> str:
    """Shorten text with an ellipsis until it fits."""
    while text and font.getlength(text + "…") > max_width:
        text = text[:-1]
    return text.rstrip() + "…"


def wrap(text: str, font, max_width: int, max_lines: int) -> list[str]:
    """Break on spaces into at most max_lines lines that fit max_width; cut text ends with an ellipsis."""
    lines: list[str] = []
    words = text.split()
    while words and len(lines) < max_lines:
        line = words.pop(0)
        if font.getlength(line) > max_width:
            line = _cut(line, font, max_width)
        while words and font.getlength(f"{line} {words[0]}") <= max_width:
            line = f"{line} {words.pop(0)}"
        lines.append(line)
    if words and lines:
        lines[-1] = _cut(lines[-1], font, max_width)
    return lines


def _photo(photo: bytes | None, size: tuple[int, int], label: str) -> Image.Image:
    try:
        return ImageOps.fit(Image.open(io.BytesIO(photo or b"")).convert("RGB"), size)
    except Exception:  # no photo or not an image: a plain block keeps the ad usable
        block = Image.new("RGB", size, PALE)
        d, f = ImageDraw.Draw(block), _font(True, max(28, size[0] // 14))
        lines = wrap(label, f, int(size[0] * 0.8), 2)
        y = (size[1] - len(lines) * f.size * 1.25) / 2
        for line in lines:
            d.text(((size[0] - f.getlength(line)) / 2, y), line, font=f, fill=DEEP)
            y += f.size * 1.25
        return block


def layout(variant: dict, fmt: str, lang: str = "en") -> dict:
    """Where everything goes. Text shrinks step by step until the call to action ends above the footer."""
    w, h = FORMATS[fmt]
    if fmt == "landscape":
        photo_box = (0, 0, int(w * 0.55), h)
        x0, y0, bw = photo_box[2], 0, w - photo_box[2]
    else:
        photo_box = (0, 0, w, int(h * (0.58 if fmt == "square" else 0.6)))
        x0, y0, bw = 0, photo_box[3], w
    pad = int(min(w, h) * 0.05)
    x, tw = x0 + pad, bw - 2 * pad
    base = {"square": 56, "story": 76, "landscape": 44}[fmt]
    label = CTA_LABELS.get(lang, CTA_LABELS["en"])[variant["cta"]]
    for scale in (1, 0.9, 0.8, 0.7, 0.6, 0.5):
        hs = int(base * scale)
        fh, fb, fc, ff = _font(True, hs), _font(False, int(hs * 0.55)), _font(True, int(hs * 0.5)), _font(False, int(base * 0.42))
        head, body = wrap(variant["headline"], fh, tw, 2), wrap(variant["body"], fb, tw, 3)
        y = y0 + pad
        head_y = y
        y += len(head) * int(hs * 1.2) + int(hs * 0.2)
        body_y = y
        y += len(body) * int(fb.size * 1.3) + int(hs * 0.35)
        ch = int(fc.size * 1.9)
        cta_box = (x, y, x + fc.getlength(label) + fc.size, y + ch)
        footer_top = h - pad - int(ff.size * 1.3)
        whole = " ".join(head) == " ".join(variant["headline"].split()) and " ".join(body) == " ".join(variant["body"].split())
        if whole and cta_box[3] + pad // 2 <= footer_top:  # shrink rather than cut a word or run into the footer
            break
    return {"size": (w, h), "photo_box": photo_box, "x": x, "tw": tw, "fonts": (fh, fb, fc, ff), "head": head, "head_y": head_y,
            "hs": hs, "body": body, "body_y": body_y, "cta": label, "cta_box": cta_box, "footer_top": footer_top,
            "content_bottom": cta_box[3]}


def render_ad(variant: dict, fmt: str, photo: bytes | None, company_name: str, lang: str) -> bytes:
    """The ad image: the producer's own photo, a band with headline, body, call to action, company name and origin."""
    lay = layout(variant, fmt, lang)
    img = Image.new("RGB", lay["size"], DEEP)
    pb = lay["photo_box"]
    img.paste(_photo(photo, (pb[2] - pb[0], pb[3] - pb[1]), company_name), (pb[0], pb[1]))
    d, (fh, fb, fc, ff), x = ImageDraw.Draw(img), lay["fonts"], lay["x"]
    for i, line in enumerate(lay["head"]):
        d.text((x, lay["head_y"] + i * int(lay["hs"] * 1.2)), line, font=fh, fill=WHITE)
    for i, line in enumerate(lay["body"]):
        d.text((x, lay["body_y"] + i * int(fb.size * 1.3)), line, font=fb, fill=PALE)
    x1, y1, x2, y2 = lay["cta_box"]
    d.rounded_rectangle((x1, y1, x2, y2), radius=(y2 - y1) // 2, fill=ACCENT)
    d.text((x1 + fc.size / 2, y1 + (y2 - y1 - fc.size * 1.35) / 2), lay["cta"], font=fc, fill=WHITE)
    foot = f"{company_name} · Made in Türkiye"
    d.text((x, lay["footer_top"]), foot if ff.getlength(foot) <= lay["tw"] else _cut(foot, ff, lay["tw"]), font=ff, fill=PALE)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
