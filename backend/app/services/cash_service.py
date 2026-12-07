"""Cash planning arithmetic (pure: no I/O, no AI). Documents are dicts as stored; dates are ISO strings."""
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta

CURRENCIES = ("TRY", "EUR", "USD")
STALE_DAYS = 30
DUE_SOON_DAYS = 14


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _clean(amounts: dict) -> dict:
    """Round to 2 decimals and drop zero entries."""
    out = {c: round(v, 2) for c, v in amounts.items()}
    return {c: v for c, v in out.items() if abs(v) >= 0.005}


def remaining(item: dict) -> float:
    return round(item["amount"] - sum(p["amount"] for p in item.get("payments") or []), 2)


def item_status(item: dict) -> str:
    if item.get("cancelled"):
        return "cancelled"
    if remaining(item) <= 0.005:
        return "paid"
    return "partly_paid" if item.get("payments") else "open"


def _owed(item: dict) -> bool:
    return item_status(item) in ("open", "partly_paid")


def occurrences(cost: dict, start: date, end: date) -> list[date]:
    step = {"monthly": 1, "quarterly": 3, "yearly": 12}[cost["cadence"]]
    first = _d(cost["start_date"])
    last = _d(cost["end_date"]) if cost.get("end_date") else None
    out = []
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        if ((y - first.year) * 12 + m - first.month) % step == 0:
            d = date(y, m, min(cost["day_of_month"], monthrange(y, m)[1]))
            if start <= d <= end and d >= first and (last is None or d <= last):
                out.append(d)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def month_windows(today: date) -> list[tuple[date, date]]:
    windows = [(today, date(today.year, today.month, monthrange(today.year, today.month)[1]))]
    y, m = today.year, today.month
    for _ in range(2):
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        windows.append((date(y, m, 1), date(y, m, monthrange(y, m)[1])))
    return windows


def to_try(amounts: dict, rates: dict | None, side: str) -> float | None:
    total = 0.0
    for cur, amt in amounts.items():
        if cur == "TRY":
            total += amt
            continue
        rate = ((rates or {}).get(cur) or {}).get(side)
        if not rate:
            return None
        total += amt * rate
    return round(total, 2)


def _sum(rows: list[tuple[str, float]]) -> dict:
    acc = defaultdict(float)
    for cur, amt in rows:
        acc[cur] += amt
    return _clean(acc)


def _item_row(it: dict) -> dict:
    row = {"counterparty": it.get("counterparty"), "due_date": it["due_date"],
           "remaining": remaining(it), "currency": it["currency"]}
    ident = it.get("_id", it.get("id"))
    return ({"id": str(ident)} | row) if ident is not None else row


def forecast(items: list[dict], costs: list[dict], snapshot: dict | None, today: date, rates: dict | None) -> dict:
    live = [i for i in items if _owed(i)]
    receivables = [i for i in live if i["kind"] == "receivable"]
    payables = [i for i in live if i["kind"] == "payable"]
    as_of = _d(snapshot["as_of"]) if snapshot else None
    windows = month_windows(today)

    months, balance = [], None
    if snapshot:
        balance = dict(snapshot["amounts"])
        for i in items:  # payments dated on or before as_of are already in the snapshot
            sign = 1 if i["kind"] == "receivable" else -1
            for p in i.get("payments") or []:
                if _d(p["date"]) > as_of:
                    balance[i["currency"]] = balance.get(i["currency"], 0.0) + sign * p["amount"]

    for idx, (start, end) in enumerate(windows):
        rec_start = start
        if idx == 0 and as_of and as_of < today:
            rec_start = as_of + timedelta(days=1)
        money_in = _sum([(i["currency"], remaining(i)) for i in receivables if start <= _d(i["due_date"]) <= end])
        out_rows = [(i["currency"], remaining(i)) for i in payables
                    if (_d(i["due_date"]) <= end if idx == 0 else start <= _d(i["due_date"]) <= end)]
        out_rows += [(c["currency"], c["amount"]) for c in costs for _ in occurrences(c, rec_start, end)]
        money_out = _sum(out_rows)
        net = _clean({c: money_in.get(c, 0.0) - money_out.get(c, 0.0) for c in {*money_in, *money_out}})
        in_try, out_try = to_try(money_in, rates, "buy"), to_try(money_out, rates, "sell")
        month = {"month": f"{start.year}-{start.month:02d}", "in": money_in, "out": money_out, "net": net,
                 "balance": None, "in_try": in_try, "out_try": out_try,
                 "net_try": round(in_try - out_try, 2) if in_try is not None and out_try is not None else None,
                 "balance_try": None}
        if balance is not None:
            balance = {c: balance.get(c, 0.0) + net.get(c, 0.0) for c in {*balance, *net}}
            month["balance"] = _clean(balance)
            month["balance_try"] = to_try(month["balance"], rates, "buy")
        months.append(month)

    short_cash = None
    for m in months if snapshot else []:
        negative = m["balance_try"] < 0 if m["balance_try"] is not None else any(v < 0 for v in m["balance"].values())
        if negative:
            short_cash = {"month": m["month"], "amount_try": m["balance_try"], "amounts": m["balance"]}
            break

    overdue = [i for i in receivables if _d(i["due_date"]) < today]
    horizon = today + timedelta(days=DUE_SOON_DAYS)
    # overdue payables are the most urgent (late SGK/tax carries penalties), so they stay on the pay list
    soon = [_item_row(i) | {"kind": "payable", "overdue": _d(i["due_date"]) < today}
            for i in payables if _d(i["due_date"]) <= horizon]
    soon_rows = [(r["currency"], r["remaining"]) for r in soon]
    for c in costs:
        for d in occurrences(c, today, horizon):
            soon.append({"name": c.get("name"), "date": d.isoformat(), "amount": c["amount"],
                         "currency": c["currency"], "kind": "recurring", "overdue": False})
            soon_rows.append((c["currency"], c["amount"]))
    soon.sort(key=lambda r: r.get("due_date") or r["date"])

    return {
        "months": months,
        "short_cash": short_cash,
        "overdue_receivables": {"items": [_item_row(i) for i in overdue],
                                "totals": _sum([(i["currency"], remaining(i)) for i in overdue])},
        "due_soon": {"items": soon, "totals": _sum(soon_rows)},
        "snapshot_stale": bool(as_of and (today - as_of).days > STALE_DAYS),
    }
