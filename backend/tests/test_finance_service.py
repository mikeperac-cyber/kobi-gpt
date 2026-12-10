from datetime import date

from bson import ObjectId

from app.services import finance_service as fs

TODAY = date(2026, 12, 10)
RATES = {"date": "2026-12-10", "EUR": {"buy": 40.0, "sell": 40.2}, "USD": {"buy": 35.0, "sell": 35.2}}


def item(kind, amount, due, cur="TRY", who="X", **kw):
    return {"kind": kind, "amount": amount, "currency": cur, "due_date": due, "counterparty": who, "payments": [], **kw}


def cost(amount, day=15, cur="TRY"):
    return {"name": "Kira", "amount": amount, "currency": cur, "cadence": "monthly", "day_of_month": day, "start_date": "2026-01-01"}


def product(cost_=None, price=None):
    return {"_id": ObjectId(), "name_tr": "P", "unit_cost": cost_, "list_price": price}


def codes(items=(), costs=(), snapshot=None, products=(), rates=RATES):
    return {f["code"]: f for f in fs.findings(list(items), list(costs), snapshot, list(products), TODAY, rates)}


def test_no_data_no_findings():
    assert fs.findings([], [], None, [], TODAY, RATES) == []
    assert fs.findings([], [], None, [product(None, 100)], TODAY, RATES) == []  # no cash plan: no review, even with margin gaps


def test_short_cash():
    f = codes([item("payable", 5000, "2026-12-20")], snapshot={"as_of": "2026-12-09", "amounts": {"TRY": 1000}})
    assert f["short_cash"]["severity"] == "high" and f["short_cash"]["numbers"]["month"] == "2026-12"
    assert f["short_cash"]["numbers"]["amount_try"] == -4000.0 and f["short_cash"]["link"] == "/cash"


def test_overdue():
    f = codes([item("receivable", 1000, "2026-12-01", "EUR"), item("receivable", 500, "2026-12-05")])
    assert f["overdue"]["numbers"] == {"count": 2, "amount_try": 40500.0, "amount_EUR": 1000.0}  # TRY is amount_try already
    assert "overdue" not in codes([item("receivable", 1000, "2026-12-20")])


def test_pay_soon_gap():
    f = codes([item("payable", 3000, "2026-12-15"), item("receivable", 1000, "2026-12-18")], [cost(500, 20)])
    assert f["pay_soon_gap"]["numbers"] == {"out_try": 3500.0, "in_try": 1000.0, "gap_try": 2500.0}
    assert "pay_soon_gap" not in codes([item("payable", 1000, "2026-12-15"), item("receivable", 1000, "2026-12-18")])


def test_fx_mismatch_at_sixty_percent_not_fifty_nine():
    rec = [item("receivable", 60, "2027-01-20", "EUR"), item("receivable", 1600, "2027-01-20")]  # 2400 of 4000 TRY = 60 %
    f = codes(rec, [cost(1000)])
    assert f["fx_mismatch"]["numbers"] == {"foreign_share_pct": 60, "try_cost_share_pct": 100}
    rec59 = [item("receivable", 59, "2027-01-20", "EUR"), item("receivable", 1640, "2027-01-20")]  # 2360 of 4000 = 59 %
    assert "fx_mismatch" not in codes(rec59, [cost(1000)])


def test_concentration_needs_two_counterparties():
    f = codes([item("receivable", 800, "2027-01-20", who="Müller"), item("receivable", 200, "2027-01-20", who="Kaya")])
    assert f["concentration"]["numbers"] == {"counterparty": "Müller", "share_pct": 80} and f["concentration"]["link"] == "/leads"
    assert "concentration" not in codes([item("receivable", 800, "2027-01-20", who="Müller")])


def test_margin_findings():
    f = codes([item("receivable", 10, "2027-01-20")], products=[product(90, 100), product(None, 100), product(50, 100)])
    assert f["low_margin"]["numbers"] == {"count": 1} and f["missing_cost"]["numbers"] == {"count": 1}
    assert f["low_margin"]["link"] == "/products"


def test_stale_snapshot():
    f = codes([item("receivable", 10, "2027-01-20")], snapshot={"as_of": "2026-10-01", "amounts": {"TRY": 100000}})
    assert f["stale_snapshot"] == {"code": "stale_snapshot", "severity": "info", "numbers": {}, "link": "/cash"}


def test_no_rates_skips_try_findings():
    items = [item("payable", 3000, "2026-12-15", "EUR"), item("receivable", 800, "2026-12-01", "EUR", who="A"),
             item("receivable", 200, "2027-01-20", "EUR", who="B")]
    f = codes(items, [cost(1000)], rates=None)
    assert "overdue" in f and not {"pay_soon_gap", "fx_mismatch", "concentration"} & set(f)
    assert f["overdue"]["numbers"]["amount_try"] is None


def test_max_six_sorted_by_severity():
    items = [item("payable", 50000, "2026-12-15"), item("receivable", 100, "2026-12-01", "EUR", who="A"),
             item("receivable", 10, "2027-01-20", who="B")]
    out = fs.findings(items, [cost(1000)], {"as_of": "2026-10-01", "amounts": {"TRY": 100}},
                      [product(90, 100), product(None, 100)], TODAY, RATES)
    sev = [f["severity"] for f in out]
    assert len(out) <= 6 and sev == sorted(sev, key=["high", "medium", "info"].index)


def test_enough_cash_no_short_cash():
    assert "short_cash" not in codes([item("payable", 500, "2026-12-20")], snapshot={"as_of": "2026-12-09", "amounts": {"TRY": 1000}})


def test_concentration_skipped_when_a_currency_has_no_rate():
    items = [item("receivable", 800, "2027-01-20", "GBP", who="A"), item("receivable", 200, "2027-01-20", who="B")]
    assert "concentration" not in codes(items)
