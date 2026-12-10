"""Finance advisor: business-finance findings computed from the cash plan and the product ledger (pure, no I/O, no AI).
The AI only explains these findings; it never adds a number. Never investment advice."""
import re
from datetime import date, timedelta

from app.models.finance import AdviceItem, AdviceOut

from app.services.business_service import LOW_MARGIN_PCT, ledger_row
from app.services.cash_service import DUE_SOON_DAYS, _owed, forecast, remaining, to_try

SEVERITY = ("high", "medium", "info")
MAX_FINDINGS = 6
SHARE_PCT = 60  # fx_mismatch: both sides must be at least this lopsided
TOP_BUYER_PCT = 50


def _f(code: str, severity: str, numbers: dict, link: str) -> dict:
    return {"code": code, "severity": severity, "numbers": numbers, "link": link}


def _by_currency(rows) -> dict:
    out: dict[str, float] = {}
    for cur, amt in rows:
        out[cur] = round(out.get(cur, 0.0) + amt, 2)
    return out


def findings(items: list[dict], costs: list[dict], snapshot: dict | None, products: list[dict], today: date,
             rates: dict | None) -> list[dict]:
    if not items and not costs:  # a finance review needs the cash plan; margins alone are on the dashboard already
        return []
    out: list[dict] = []
    fc = forecast(items, costs, snapshot, today, rates)
    if fc["short_cash"]:
        out.append(_f("short_cash", "high", {"month": fc["short_cash"]["month"], "amount_try": fc["short_cash"]["amount_try"]}, "/cash"))
    overdue = fc["overdue_receivables"]
    if overdue["items"]:
        totals = overdue["totals"]
        out.append(_f("overdue", "high", {"count": len(overdue["items"]), "amount_try": to_try(totals, rates, "buy"),
                                          **{f"amount_{c}": v for c, v in totals.items() if c != "TRY"}}, "/cash"))
    receivables = [i for i in items if i["kind"] == "receivable" and _owed(i)]
    if rates:
        horizon = today + timedelta(days=DUE_SOON_DAYS)
        coming = _by_currency((i["currency"], remaining(i)) for i in receivables
                              if today <= date.fromisoformat(i["due_date"]) <= horizon)
        out_try, in_try = to_try(fc["due_soon"]["totals"], rates, "sell"), to_try(coming, rates, "buy")
        if out_try is not None and in_try is not None and out_try > in_try:
            out.append(_f("pay_soon_gap", "medium", {"out_try": out_try, "in_try": in_try, "gap_try": round(out_try - in_try, 2)}, "/cash"))

        open_rec = _by_currency((i["currency"], remaining(i)) for i in receivables)
        rec_try = to_try(open_rec, rates, "buy")
        foreign_try = to_try({c: v for c, v in open_rec.items() if c != "TRY"}, rates, "buy")
        cost_cur = _by_currency((c, v) for m in fc["months"] for c, v in m["out"].items())
        cost_try = to_try(cost_cur, rates, "sell")
        if rec_try and cost_try and foreign_try is not None:
            foreign_pct, try_cost_pct = 100 * foreign_try / rec_try, 100 * cost_cur.get("TRY", 0.0) / cost_try
            if foreign_pct >= SHARE_PCT and try_cost_pct >= SHARE_PCT:
                out.append(_f("fx_mismatch", "medium", {"foreign_share_pct": round(foreign_pct), "try_cost_share_pct": round(try_cost_pct)}, "/cash"))

        per_buyer: dict[str, float] = {}
        priced = True  # a currency without a rate would skew the shares
        for i in receivables:
            v = to_try({i["currency"]: remaining(i)}, rates, "buy")
            priced = priced and v is not None
            per_buyer[i["counterparty"]] = per_buyer.get(i["counterparty"], 0.0) + (v or 0.0)
        total = sum(per_buyer.values())
        if priced and len(per_buyer) >= 2 and total > 0:
            top, amount = max(per_buyer.items(), key=lambda kv: kv[1])
            if 100 * amount / total >= TOP_BUYER_PCT:
                out.append(_f("concentration", "medium", {"counterparty": top, "share_pct": round(100 * amount / total)}, "/leads"))
    if fc["snapshot_stale"]:
        out.append(_f("stale_snapshot", "info", {}, "/cash"))

    rows = [ledger_row(p) for p in products]
    low = sum(r["margin_pct"] is not None and r["margin_pct"] < LOW_MARGIN_PCT for r in rows)
    missing = sum(r["unit_cost"] is None for r in rows)
    if low:
        out.append(_f("low_margin", "medium", {"count": low}, "/products"))
    if missing:
        out.append(_f("missing_cost", "info", {"count": missing}, "/products"))
    out.sort(key=lambda f: (SEVERITY.index(f["severity"]), f["code"]))
    return out[:MAX_FINDINGS]


_TOKEN = re.compile(r"\d(?:[\d.,]*\d)?")
# never investment advice: no product, currency, gold or bank product to buy, no hedging instruments
BANNED = re.compile(r"\b(?:yatır|hisse|fon|kripto|borsa|altın|mevduat|tahvil|bono|faiz|forward|vadeli işlem|hedge|bitcoin"
                    r"|(?:döviz|dolar|euro|avro|sterlin)\w*\s+al|invest|stock|fund|crypto|gold|deposit|bond)", re.I)
TR_MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
EN_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def month_name(ym: str, tr: bool) -> str:
    y, m = ym.split("-")
    return f"{(TR_MONTHS if tr else EN_MONTHS)[int(m) - 1]} {y}"


def _readings(token: str) -> set[float]:
    """A token read as Turkish ("12.345,67") and as English ("12,345.67")."""
    out = set()
    for s in (token.replace(".", "").replace(",", "."), token.replace(",", "")):
        try:
            out.add(float(s))
        except ValueError:
            pass
    return out


def _numbers_ok(text: str, numbers: dict) -> bool:
    """Every number in the text equals one of the finding's numbers by value (405.000 is not 40500, 20 is not 2).
    Strings (month, customer) count only as a whole, so "12" from "2026-12" cannot pass as an amount."""
    for v in numbers.values():
        if isinstance(v, str) and v:
            names = {month_name(v, True), month_name(v, False)} if re.fullmatch(r"\d{4}-\d{2}", v) else set()
            for w in {v} | names:
                text = re.sub(re.escape(w), " ", text, flags=re.I)
    values = [abs(float(v)) for v in numbers.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return all(any(abs(r - v) < 0.005 for r in _readings(t) for v in values) for t in _TOKEN.findall(text))


def check_advice(out: AdviceOut, found: list[dict]) -> AdviceOut:
    """Keep an item only for a real finding, with only that finding's numbers and no investment words."""
    by_code = {f["code"]: f["numbers"] for f in found}
    return AdviceOut(items=[i for i in out.items if i.code in by_code and not BANNED.search(i.text) and _numbers_ok(i.text, by_code[i.code])],
                     ask_accountant=[q[:200] for q in out.ask_accountant if not re.search(r"\d", q) and not BANNED.search(q)][:3])


def _money(v, tr: bool) -> str:
    s = f"{abs(v):,.2f}"
    return s.translate(str.maketrans(",.", ".,")) if tr else s


_TEMPLATES = {  # (tr, en); {amount} etc. are filled from the finding's numbers
    "short_cash": ("{month} ayında tahmini {amount} TL nakit açığı görünüyor. Ödeme ve tahsilat tarihlerini bu aya göre yeniden planlayın.",
                   "Cash may run short in {month} by an estimated {amount} TRY. Re-plan payment and collection dates for that month."),
    "overdue": ("{count} alacağın vadesi geçti{amount_part}. Bu hafta bu müşterileri arayıp kesin bir ödeme tarihi alın.",
                "{count} receivables are overdue{amount_part}. Call these customers this week and agree a firm payment date."),
    "pay_soon_gap": ("Önümüzdeki iki haftada ödemeleriniz (tahmini {out} TL) gelecek tahsilatları (tahmini {inn} TL) {gap} TL aşıyor. "
                     "Hangi ödemenin tarihini konuşabileceğinize bakın.",
                     "In the next two weeks your payments (estimated {out} TRY) exceed expected collections (estimated {inn} TRY) by {gap} TRY. "
                     "See which payment date you can renegotiate."),
    "fx_mismatch": ("Açık alacaklarınızın %{fp} kadarı döviz, önümüzdeki giderlerinizin %{tp} kadarı TL. Kur değiştikçe elinize geçen TL tutarı da değişir. "
                    "Bunu mali müşavirinizle konuşun.",
                    "{fp}% of your open receivables are in foreign currency while {tp}% of your coming costs are in TRY. "
                    "Exchange-rate moves change what you receive in TRY; discuss this with your accountant."),
    "concentration": ("Açık alacaklarınızın %{share} kadarı tek müşteriden: {who}. Yeni alıcılar bulmak bu riski azaltır.",
                      "{share}% of your open receivables come from one customer: {who}. Finding new buyers lowers this risk."),
    "low_margin": ("{count} ürünün kâr marjı düşük. Fiyatını veya maliyetini gözden geçirin.",
                   "{count} products have a low margin. Review their price or cost."),
    "missing_cost": ("{count} ürünün birim maliyeti girilmemiş. Kârınızı görmek için maliyetleri ekleyin.",
                     "{count} products have no unit cost; add the costs so you can see your profit."),
    "stale_snapshot": ("Kasa ve banka bakiyeniz uzun süredir güncellenmedi. Tahminlerin doğru olması için bugünkü bakiyeyi girin.",
                       "Your cash and bank balance has not been updated for a while. Enter today's balance so the estimates stay right."),
}


def fallback_advice(found: list[dict], lang: str) -> AdviceOut:
    tr = lang == "tr"
    items = []
    for f in found:
        n = f["numbers"]
        money = lambda k: _money(n[k], tr) if n.get(k) is not None else "?"  # noqa: E731
        if f["code"] == "short_cash" and n.get("amount_try") is None:
            text = (f"{month_name(n['month'], True)} ayında nakit açığı görünüyor. Ödeme ve tahsilat tarihlerini bu aya göre yeniden planlayın." if tr else
                    f"Cash may run short in {month_name(n['month'], False)}. Re-plan payment and collection dates for that month.")
        else:
            amount_part = "" if n.get("amount_try") is None else (f" (tahmini {money('amount_try')} TL)" if tr else f" (estimated {money('amount_try')} TRY)")
            text = _TEMPLATES[f["code"]][0 if tr else 1].format(
                month=month_name(n["month"], tr) if n.get("month") else "", amount=money("amount_try"), count=n.get("count", ""), amount_part=amount_part,
                out=money("out_try"), inn=money("in_try"), gap=money("gap_try"), fp=n.get("foreign_share_pct", ""),
                tp=n.get("try_cost_share_pct", ""), share=n.get("share_pct", ""), who=n.get("counterparty", ""))
        items.append(AdviceItem(code=f["code"], text=text[:300]))
    return AdviceOut(items=items, ask_accountant=[])


def complete(out: AdviceOut, found: list[dict], lang: str) -> AdviceOut:
    """One item per finding, in findings order: the AI's where it survived the check, the template's otherwise."""
    mine = {i.code: i for i in out.items}
    filler = {i.code: i for i in fallback_advice(found, lang).items}
    return AdviceOut(items=[mine.get(f["code"]) or filler[f["code"]] for f in found], ask_accountant=out.ask_accountant)

