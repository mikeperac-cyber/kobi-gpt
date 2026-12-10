"""Finance advisor: business-finance findings computed from the cash plan and the product ledger (pure, no I/O, no AI).
The AI only explains these findings; it never adds a number. Never investment advice."""
from datetime import date, timedelta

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
    out: list[dict] = []
    if items or costs:
        fc = forecast(items, costs, snapshot, today, rates)
        if fc["short_cash"]:
            out.append(_f("short_cash", "high", {"month": fc["short_cash"]["month"], "amount_try": fc["short_cash"]["amount_try"]}, "/cash"))
        overdue = fc["overdue_receivables"]
        if overdue["items"]:
            totals = overdue["totals"]
            out.append(_f("overdue", "high", {"count": len(overdue["items"]), "amount_try": to_try(totals, rates, "buy"),
                                              **{f"amount_{c}": v for c, v in totals.items()}}, "/cash"))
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
