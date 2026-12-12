"""PDF rendering (reportlab). Takes already-public dicts only: never a product document (price_floor stays out)."""
import io
import json
from datetime import date, datetime
from pathlib import Path
from xml.sax.saxutils import escape

import qrcode
from app.core.markets import text_language
from app.services.logistics_service import render_formula
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, Image, PageTemplate, Paragraph, Spacer, Table, TableStyle

BRAND = colors.HexColor("#C8102E")
_APP = Path(__file__).resolve().parents[1]
STRINGS = json.loads((_APP / "pdf_strings.json").read_text(encoding="utf-8"))
_registered = False


def register_fonts() -> None:
    global _registered
    if _registered:
        return
    pdfmetrics.registerFont(TTFont("NotoSans", str(_APP / "assets/fonts/NotoSans-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("NotoSans-Bold", str(_APP / "assets/fonts/NotoSans-Bold.ttf")))
    pdfmetrics.registerFontFamily("NotoSans", normal="NotoSans", bold="NotoSans-Bold")
    _registered = True


def _style(name, font="NotoSans", size=9.5, **kw):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=size * 1.35, **kw)


def _fmt_date(v, lang: str, months: list[str]) -> str:
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v)
        except ValueError:
            return v
    if not isinstance(v, (date, datetime)):
        return ""
    return f"{v.day:02d}.{v.month:02d}.{v.year}" if lang == "tr" else f"{v.day} {months[v.month]} {v.year}"


def _p(text, style) -> Paragraph:
    return Paragraph(escape(str(text or "")), style)


def _url(u: str, style, label: str) -> Paragraph:
    shown = escape(u).replace("/", "/​")  # break points so long URLs wrap inside the page
    return Paragraph(f'{label}: <a href="{escape(u)}" color="#1a55b3">{shown}</a>', style)


def readiness_pdf(report: dict, company_public: dict, lang: str) -> bytes:
    register_fonts()
    t = STRINGS[lang if lang in STRINGS else "tr"]
    h1 = _style("h1", "NotoSans-Bold", 18, textColor=BRAND)
    h2 = _style("h2", "NotoSans-Bold", 12, textColor=BRAND, spaceBefore=10, spaceAfter=4)
    h3 = _style("h3", "NotoSans-Bold", 10.5, spaceBefore=6)
    b, bold = _style("b"), _style("bold", "NotoSans-Bold")
    title_st = _style("it", "NotoSans-Bold", leftIndent=8, spaceBefore=6)
    small = _style("small", size=8.5, textColor=colors.HexColor("#444444"), leftIndent=8)
    body = _style("body", leftIndent=8, spaceBefore=3)
    d = lambda v: _fmt_date(v, lang, t["months"])  # noqa: E731
    contact = company_public.get("contact") or {}
    city = f', {company_public["city"]}' if company_public.get("city") else ""
    story = [_p(t["title"], h1), Spacer(1, 4), _p(f'{t["company"]}: {company_public.get("name", "")}{city}', bold),
             _p(" · ".join(str(contact[k]) for k in ("email", "phone", "website") if contact.get(k)), small),
             _p(f'{t["date"]}: {d(report.get("created_at") or datetime.now())}', b),
             _p(f'{t["product"]}: {report.get("product_name", "")} · {t["country"]}: {report.get("country", "")}', b),
             _p(f'{t["gtip"]}: {report.get("hs6", "")}', bold), _p(t["gtip_warning"], b), _p(t["checklist"], h2)]
    for side in ("TR", "DEST"):
        rows = [i for i in report.get("checklist", []) if i["side"] == side]
        if rows:
            story.append(_p(t[side], h3))
        for i in rows:
            na = "" if i.get("applies", True) else " — " + t["not_applicable"]
            story += [_p(f'{i[f"title_{lang}"]} — {t[i["level"]]}{na}', title_st), _p(i.get("summary"), body)]
            if (i.get("reason") or "").strip() not in ("", (i.get("summary") or "").strip()):
                story.append(_p(f'{t["ai"]}: {i["reason"]}', small))
            story += [_url(i["source_url"], small, t["source"]),
                      _p(t["verified"].format(d=d(i["last_verified"])) if i.get("last_verified") else t["unverified"], small),
                      _p(t["done"] if i.get("done") else t["todo"], small)]
    if report.get("no_match"):
        story += [Spacer(1, 6), _p(t["no_match"], bold)] + [_p("• " + e, b) for e in t["experts"]]
    if report.get("incentives"):
        story.append(_p(t["incentives"], h2))
        for i in report["incentives"]:
            story += [_p(f'{i[f"name_{lang}"]} ({i.get("provider", "")})', title_st), _p(f'{t["why"]}', bold),
                      _p(i.get("summary"), body)]
            if (i.get("why") or "").strip() not in ("", (i.get("summary") or "").strip()):
                story.append(_p(f'{t["ai"]}: {i["why"]}', small))
            story.append(_url(i["source_url"], small, t["source"]))
    story += [_p(t["score"], h2), _p(f'{report.get("score", 0)} / 100', bold), _p(t["formula"], small)]
    if report.get("next_steps"):
        story.append(_p(t["next_steps"], h2))
        story += [_p(f'{n}. {s["text"]}', b) for n, s in enumerate(report["next_steps"][:3], 1)]

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(BRAND)
        canvas.rect(0, A4[1] - 8 * mm, A4[0], 8 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.setFont("NotoSans", 7.5)
        canvas.drawString(18 * mm, 10 * mm, t["footer"])
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, t["page"].format(n=doc.page))
        canvas.restoreState()

    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, title=t["title"], author="KOBİ-GPT")
    doc.addPageTemplates(PageTemplate(id="p", onPage=page, frames=[
        Frame(18 * mm, 16 * mm, A4[0] - 36 * mm, A4[1] - 34 * mm, id="f")]))
    doc.build(story)
    return buf.getvalue()


def _money(v: float, cur: str, lang: str) -> str:
    s = f"{v:,.2f}"
    if lang != "en":  # de / tr: 1.234,56
        s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} {cur}"


def quote_pdf(quote: dict, company_public: dict, product_public: dict, lang: str) -> bytes:
    """Buyer quote. Inputs are already public (no floor): see Decision 12."""
    register_fonts()
    t = STRINGS["quote"][lang if lang in STRINGS["quote"] else "en"]
    h1 = _style("h1", "NotoSans-Bold", 20, textColor=BRAND)
    h2 = _style("h2", "NotoSans-Bold", 11, textColor=BRAND, spaceBefore=10, spaceAfter=3)
    b, bold = _style("b"), _style("bold", "NotoSans-Bold")
    small = _style("small", size=8.5, textColor=colors.HexColor("#444444"))
    d = lambda v: _fmt_date(v, "en" if lang == "en" else "tr", STRINGS["en"]["months"])  # noqa: E731
    cur, buyer = quote["currency"], quote.get("buyer") or {}
    contact = company_public.get("contact") or {}
    city = f', {company_public["city"]}' if company_public.get("city") else ""
    unit = t["units"].get(quote.get("unit"), quote.get("unit") or "")
    cell = lambda x, st=b: Paragraph(escape(str(x)), st)  # noqa: E731
    line_total = round(quote["quantity"] * quote["unit_price"], 2)
    rows = [[cell(t[k], bold) for k in ("product", "qty", "unit_price", "line_total")],
            [cell(product_public.get("name", "")), cell(f'{quote["quantity"]:g} {unit}'),
             cell(_money(quote["unit_price"], cur, lang)), cell(_money(line_total, cur, lang))]]
    tbl = Table(rows, colWidths=[70 * mm, 30 * mm, 35 * mm, 35 * mm])
    tbl.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.8, BRAND), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story = [_p(t["title"], h1), Spacer(1, 4), _p(f'{company_public.get("name", "")}{city}', bold),
             _p(" · ".join(str(contact[k]) for k in ("email", "phone", "website") if contact.get(k)), small),
             _p(f'{t["to"]}: {buyer.get("company_name", "")} {buyer.get("contact_name", "")}'.strip(), b),
             _p(f'{t["date"]}: {d(quote.get("created_at") or datetime.now())} · {t["valid"]}: {d(quote["valid_until"])}', b),
             Spacer(1, 8), tbl, _p(t["incoterm"], h2),
             _p(f'{quote["incoterm"]} – {t["incoterms"][quote["incoterm"]]}', b),
             _p(t["terms"], h2), _p(t["payment"][quote["payment_terms"]], b), _p(t["logistics"], h2)]
    est = quote.get("logistics_estimate") or {}
    if quote.get("freight_included") and est:
        story.append(_p(t["freight_est"], bold))
        for ln in est.get("lines", []):
            story.append(_p(f'{t[(k := ln["label_key"].rsplit(".", 1)[1])]}: {render_formula(ln, t["f"][k], lang)}', small))
    else:
        story.append(_p(t["not_included"], b))
    story += [Spacer(1, 8), _p(f'{t["total"]}: {_money(quote["total"], cur, lang)}', _style("tot", "NotoSans-Bold", 13)),
              Spacer(1, 6), _p(t["footer"], small)]

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(BRAND)
        canvas.rect(0, A4[1] - 8 * mm, A4[0], 8 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.setFont("NotoSans", 7.5)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, t["page"].format(n=doc.page))
        canvas.restoreState()

    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, title=t["title"], author="KOBİ-GPT")
    doc.addPageTemplates(PageTemplate(id="p", onPage=page, frames=[
        Frame(18 * mm, 16 * mm, A4[0] - 36 * mm, A4[1] - 34 * mm, id="f")]))
    doc.build(story)
    return buf.getvalue()


def trade_doc_pdf(kind: str, quote: dict, company_public: dict, product_public: dict, lang: str) -> bytes:
    """Proforma invoice or packing list for an approved quote, in the buyer's language.
    Weights not known to the app are left as blanks for the producer; estimates are labelled."""
    register_fonts()
    lang = text_language(lang, STRINGS["docs"])
    t, tq = STRINGS["docs"][lang], STRINGS["quote"][lang]
    h1 = _style("h1", "NotoSans-Bold", 20, textColor=BRAND)
    h2 = _style("h2", "NotoSans-Bold", 10, textColor=BRAND, spaceBefore=8, spaceAfter=2)
    b, bold = _style("b"), _style("bold", "NotoSans-Bold")
    small = _style("small", size=8.5, textColor=colors.HexColor("#444444"))
    d = lambda v: _fmt_date(v, "en" if lang == "en" else "tr", STRINGS["en"]["months"])  # noqa: E731
    cell = lambda x, st=b: Paragraph(escape(str(x)), st)  # noqa: E731
    lines = lambda xs: Paragraph("<br/>".join(escape(str(x)) for x in xs if x), b)  # noqa: E731
    cur, buyer, contact = quote["currency"], quote.get("buyer") or {}, company_public.get("contact") or {}
    unit = tq["units"].get(quote.get("unit"), quote.get("unit") or "")
    qty = f'{quote["quantity"]:g} {unit}'
    hs = product_public.get("hs_code") or t["hs_missing"]
    seller = [company_public.get("name", ""), company_public.get("city") and f'{company_public["city"]}, {t["origin_val"]}',
              *(contact.get(k) for k in ("email", "phone", "website"))]
    party = Table([[cell(t["seller"], bold), cell(t["buyer"], bold)],
                   [lines(seller), lines((buyer.get("company_name"), buyer.get("contact_name"), buyer.get("country")))]],
                  colWidths=[87 * mm, 87 * mm])
    party.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.5, BRAND)]))
    no = f'{"PI" if kind == "proforma" else "PL"}-{quote["id"][-6:].upper()}'
    story = [_p(t[kind], h1), _p(f'{t["no"]} {no} · {t["date"]}: {d(datetime.now())}', b),
             _p(f'{t["ref"]} {d(quote.get("created_at"))}', small), Spacer(1, 6), party, Spacer(1, 8)]
    grid = TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.8, BRAND), ("VALIGN", (0, 0), (-1, -1), "TOP")])
    if kind == "proforma":
        line_total = round(quote["quantity"] * quote["unit_price"], 2)
        rows = [[cell(t[k], bold) for k in ("product", "hs", "qty", "unit_price", "line_total")],
                [cell(product_public.get("name", "")), cell(hs), cell(qty),
                 cell(_money(quote["unit_price"], cur, lang)), cell(_money(line_total, cur, lang))]]
        est = quote.get("logistics_estimate") or {}
        if quote.get("freight_included") and est.get("freight_eur") is not None:
            rows.append([cell(t["freight"]), "", "", "", cell(_money(est["freight_eur"], "EUR", lang))])
        tbl = Table(rows, colWidths=[52 * mm, 30 * mm, 28 * mm, 32 * mm, 32 * mm])
        tbl.setStyle(grid)
        story += [tbl, Spacer(1, 6), _p(f'{t["total"]}: {_money(quote["total"], cur, lang)}', _style("tot", "NotoSans-Bold", 13)),
                  _p(t["incoterm"], h2), _p(f'{quote["incoterm"]} – {tq["incoterms"][quote["incoterm"]]}', b),
                  _p(t["payment"], h2), _p(tq["payment"][quote["payment_terms"]], b),
                  _p(f'{t["valid"]}: {d(quote["valid_until"])} · {t["origin"]}: {t["origin_val"]}', b),
                  Spacer(1, 8), _p(t["proforma_note"], small)]
    else:
        w = quote.get("unit_weight_kg")
        net = f'{w * quote["quantity"]:,.1f} kg' if w else t["unknown"]
        gross = (quote.get("logistics_estimate") or {}).get("gross_kg")
        rows = [[cell(t[k], bold) for k in ("product", "hs", "qty", "net")],
                [cell(product_public.get("name", "")), cell(hs), cell(qty), cell(net)]]
        tbl = Table(rows, colWidths=[62 * mm, 34 * mm, 38 * mm, 40 * mm])
        tbl.setStyle(grid)
        blank = "_" * 28
        story += [tbl, Spacer(1, 8),
                  _p(f'{t["gross"]}: {f"{gross:,.1f} kg" if gross else t["unknown"]}', b),
                  _p(f'{t["packages"]}: {blank}', b), _p(f'{t["dims"]}: {blank}', b), _p(f'{t["marks"]}: {blank}', b),
                  _p(f'{t["incoterm"]}: {quote["incoterm"]} · {t["origin"]}: {t["origin_val"]}', b),
                  Spacer(1, 8), _p(t["packing_note"], small)]
    story += [Spacer(1, 28), _p("_" * 50, b), _p(t["sign"], small)]

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(BRAND)
        canvas.rect(0, A4[1] - 8 * mm, A4[0], 8 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.setFont("NotoSans", 7.5)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, t["page"].format(n=doc.page))
        canvas.restoreState()

    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, title=t[kind], author="KOBİ-GPT")
    doc.addPageTemplates(PageTemplate(id="p", onPage=page, frames=[
        Frame(18 * mm, 16 * mm, A4[0] - 36 * mm, A4[1] - 34 * mm, id="f")]))
    doc.build(story)
    return buf.getvalue()


def pitch_pdf(pitch: dict, company_public: dict, product_public: dict, photo: bytes | None,
              storefront_url: str | None, lang: str, buyer_name: str = "") -> bytes:
    """One-page product sheet for a lead. Inputs are already public (no floor, no prices)."""
    register_fonts()
    t = STRINGS["pitch"][lang if lang in STRINGS["pitch"] else "en"]
    h1 = _style("h1", "NotoSans-Bold", 20, textColor=BRAND, spaceAfter=6)
    h2 = _style("h2", "NotoSans-Bold", 11, textColor=BRAND, spaceBefore=10, spaceAfter=3)
    b, bold = _style("b", size=10.5), _style("bold", "NotoSans-Bold", 11)
    city = f', {company_public["city"]}' if company_public.get("city") else ""
    story = [_p(f'{company_public.get("name", "")}{city}', bold), Spacer(1, 6), _p(pitch["headline"], h1)]
    if photo:
        try:
            w, h = ImageReader(io.BytesIO(photo)).getSize()
            width = min(80 * mm, 100 * mm * w / h)  # <= 8 cm wide and <= 10 cm tall, aspect kept
            story += [Image(io.BytesIO(photo), width=width, height=width * h / w, hAlign="LEFT"), Spacer(1, 6)]
        except Exception:  # unreadable photo: the sheet is still useful without it
            pass
    story += [_p(f"• {x}", _style("pt", size=10.5, leftIndent=10, spaceBefore=3)) for x in pitch["points"]]
    if pitch.get("why_you"):
        story += [_p(t["why"], h2), _p(pitch["why_you"], b)]
    if product_public.get("moq"):
        unit = t["units"].get(product_public.get("unit"), product_public.get("unit") or "")
        story += [Spacer(1, 6), _p(f'{t["min_order"]}: {product_public["moq"]:g} {unit}'.strip(), b)]
    if company_public.get("certifications"):
        story.append(_p(f'{t["certifications"]}: {", ".join(company_public["certifications"])}', b))
    if storefront_url:
        qr = io.BytesIO()
        qrcode.make(storefront_url).save(qr, format="PNG")
        story += [Spacer(1, 10), Image(io.BytesIO(qr.getvalue()), width=28 * mm, height=28 * mm, hAlign="LEFT"),
                  _url(storefront_url, _style("u", size=9), t["visit"])]

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(BRAND)
        canvas.rect(0, A4[1] - 8 * mm, A4[0], 8 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.setFont("NotoSans", 8)
        if buyer_name:
            canvas.drawString(18 * mm, 10 * mm, t["prepared"].format(name=buyer_name))
        canvas.restoreState()

    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, title=t["title"], author="KOBİ-GPT")
    doc.addPageTemplates(PageTemplate(id="p", onPage=page, frames=[
        Frame(18 * mm, 16 * mm, A4[0] - 36 * mm, A4[1] - 34 * mm, id="f")]))
    doc.build(story)
    return buf.getvalue()


def _num_text(v, lang: str, min_dec: int = 0) -> str:
    """1234.5 -> "1.234,5" (tr/de) or "1,234.5" (en); keeps every decimal the record has, up to 4."""
    v = float(v)
    dec = max(min_dec, len(f"{v:.4f}".rstrip("0").split(".")[1]))
    s = f"{v:,.{dec}f}"
    return s if lang == "en" else s.replace(",", "X").replace(".", ",").replace("X", ".")


def _contract_values(template: dict, fields: dict, lang: str) -> dict:
    from app.services.contract_service import load_choices
    s, choices = STRINGS["contract"][lang], load_choices()
    v = {k: "" if fields.get(k) is None else str(fields[k]) for k in template["fields"]}
    if fields.get("contract_date"):
        d = date.fromisoformat(str(fields["contract_date"]))
        v["contract_date"] = f"{d.day} {STRINGS['en']['months'][d.month]} {d.year}" if lang == "en" else f"{d.day:02d}.{d.month:02d}.{d.year}"
    for k, dec in (("quantity", 0), ("unit_price", 2), ("freight", 2), ("total", 2), ("delivery_weeks", 0), ("term_years", 0)):
        if k in v and fields.get(k) not in (None, ""):
            v[k] = _num_text(fields[k], lang, dec)
    if v.get("buyer_country"):
        v["buyer_country"] = STRINGS["contract_countries"][lang].get(v["buyer_country"], v["buyer_country"])
    if v.get("unit"):
        v["unit"] = STRINGS["quote"][lang]["units"].get(v["unit"], v["unit"])
    if "purpose" in v and not v["purpose"].strip():
        v["purpose"] = s["default_purpose"]
    for group in ("payment_terms", "governing_law", "forum"):
        v[f"{group}_text"] = choices[group].get(fields.get(group) or "", {}).get(lang, "")
    return v


def contract_pdf(template: dict, fields: dict, langs: tuple[str, str], final: bool, reviewed: bool) -> bytes:
    """Turkish text, then the buyer's language under it (smaller, grey). Clause text only from the template; field values escaped."""
    register_fonts()
    main, other = langs[0], langs[1] if langs[1] in template["title"] else "en"
    h1 = _style("h1", "NotoSans-Bold", 16, textColor=BRAND)
    h1b = _style("h1b", "NotoSans", 11, textColor=colors.HexColor("#555555"))
    h2 = _style("h2", "NotoSans-Bold", 10.5, spaceBefore=9, spaceAfter=2)
    b = _style("b", spaceAfter=2)
    grey = _style("grey", size=8.5, textColor=colors.HexColor("#555555"), spaceAfter=2)
    vals = {lang: _contract_values(template, fields, lang) for lang in (main, other)}
    fill = lambda text, lang: text.format_map(vals[lang])  # noqa: E731
    story = [_p(template["title"][main], h1), _p(template["title"][other], h1b), Spacer(1, 6)]
    for i, c in enumerate(template["clauses"], 1):
        story += [_p(f'{i}. {c["title"][main]} / {c["title"][other]}', h2), _p(fill(c["text"][main], main), b),
                  _p(fill(c["text"][other], other), grey)]
    s, so = STRINGS["contract"][main], STRINGS["contract"][other]
    label = lambda k: f"{s[k]} / {so[k]}"  # noqa: E731
    sales = template["kind"] == "sales_contract"
    heads = [label("seller") if sales else label("party_a") + " 1", label("buyer") if sales else label("party_a") + " 2"]
    names = [fields.get("seller_name", ""), fields.get("buyer_name", "")]
    rows = [[_p(h, _style("sb", "NotoSans-Bold")) for h in heads], [_p(n, b) for n in names]]
    rows += [[_p(f"{label(k)}: ______________________", b)] * 2 for k in ("name", "title", "date", "signature")]
    sig = Table(rows, colWidths=[85 * mm, 85 * mm])
    sig.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6)]))
    story += [Spacer(1, 10), sig]

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(BRAND)
        canvas.rect(0, A4[1] - 8 * mm, A4[0], 8 * mm, stroke=0, fill=1)
        y = A4[1] - 14 * mm
        canvas.setFont("NotoSans-Bold", 9)
        if not final:
            canvas.drawString(18 * mm, y, f"{s['draft']} · {so['draft']}")
            y -= 4.5 * mm
        if not reviewed:
            canvas.setFont("NotoSans", 8)
            canvas.drawString(18 * mm, y, f"{s['unreviewed']} {so['unreviewed']}")
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.setFont("NotoSans", 7.5)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, s["page"].format(n=doc.page))
        canvas.restoreState()

    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, title=template["title"][main], author="KOBİ-GPT")
    doc.addPageTemplates(PageTemplate(id="p", onPage=page, frames=[
        Frame(18 * mm, 16 * mm, A4[0] - 36 * mm, A4[1] - 40 * mm, id="f")]))
    doc.build(story)
    return buf.getvalue()
