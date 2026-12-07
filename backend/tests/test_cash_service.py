from datetime import date

from app.services import cash_service as cs

TODAY = date(2026, 12, 7)


def item(kind, amount, due, cur="TRY", payments=None, **kw):
    return {"kind": kind, "amount": amount, "currency": cur, "due_date": due, "payments": payments or [],
            "counterparty": "X", **kw}


def cost(amount, day, start, cadence="monthly", end=None, cur="TRY"):
    return {"name": "Kira", "amount": amount, "currency": cur, "cadence": cadence, "day_of_month": day,
            "start_date": start, "end_date": end}


def run(items=(), costs=(), snapshot=None, rates=None):
    return cs.forecast(list(items), list(costs), snapshot, TODAY, rates)


def test_remaining_and_status():
    it = item("payable", 100, "2026-12-20", payments=[{"date": "2026-12-01", "amount": 30}])
    assert cs.remaining(it) == 70.0 and cs.item_status(it) == "partly_paid"
    it["payments"] = [{"date": "2026-12-01", "amount": 100}]
    assert cs.item_status(it) == "paid"
    assert cs.item_status(item("payable", 100, "2026-12-20", cancelled=True)) == "cancelled"
    assert cs.item_status(item("payable", 100, "2026-12-20")) == "open"


def test_recurring_day_31_and_end_date():
    c = cost(10, 31, "2026-12-01")
    assert cs.occurrences(c, date(2027, 2, 1), date(2027, 2, 28)) == [date(2027, 2, 28)]
    c["end_date"] = "2027-01-15"
    assert cs.occurrences(c, date(2027, 2, 1), date(2027, 2, 28)) == []


def test_quarterly_and_yearly():
    q = cost(10, 10, "2026-11-01", "quarterly")
    assert cs.occurrences(q, date(2026, 12, 1), date(2027, 2, 28)) == [date(2027, 2, 10)]
    y = cost(10, 5, "2026-06-05", "yearly")
    assert cs.occurrences(y, date(2026, 12, 1), date(2027, 2, 28)) == []


def test_month_windows():
    w = cs.month_windows(TODAY)
    assert w[0] == (date(2026, 12, 7), date(2026, 12, 31))
    assert w[1] == (date(2027, 1, 1), date(2027, 1, 31))
    assert w[2] == (date(2027, 2, 1), date(2027, 2, 28))


def test_overdue_receivable_not_counted_overdue_payable_counted():
    f = run([item("receivable", 500, "2026-12-01", "EUR", _id="r1"), item("payable", 300, "2026-12-01")])
    assert f["months"][0]["in"] == {}
    assert f["overdue_receivables"]["totals"] == {"EUR": 500.0}
    assert f["overdue_receivables"]["items"][0]["id"] == "r1"
    assert f["months"][0]["out"] == {"TRY": 300.0}


def test_balance_from_snapshot_and_later_payments():
    snap = {"as_of": "2026-12-01", "amounts": {"TRY": 1000}}
    paid = item("receivable", 200, "2026-12-05", payments=[{"date": "2026-12-05", "amount": 200}])
    assert run([paid], snapshot=snap)["months"][0]["balance"]["TRY"] == 1200.0
    paid["payments"][0]["date"] = "2026-11-30"
    assert run([paid], snapshot=snap)["months"][0]["balance"]["TRY"] == 1000.0


def test_recurring_between_as_of_and_today_counted():
    snap = {"as_of": "2026-12-01", "amounts": {"TRY": 1000}}
    m = run(costs=[cost(100, 3, "2026-01-01")], snapshot=snap)["months"][0]
    assert m["out"] == {"TRY": 100.0} and m["balance"]["TRY"] == 900.0


def test_short_cash_month():
    snap = {"as_of": "2026-12-07", "amounts": {"TRY": 100}}
    f = run(costs=[cost(80, 15, "2026-12-01")], snapshot=snap)
    assert f["short_cash"]["month"] == "2027-01"
    assert f["short_cash"]["amount_try"] == -60.0
    assert run(costs=[cost(80, 15, "2026-12-01")])["short_cash"] is None


def test_no_rates_per_currency_only():
    items = [item("receivable", 100, "2026-12-20", "EUR"), item("payable", 40, "2026-12-21", "EUR")]
    snap = {"as_of": "2026-12-07", "amounts": {"EUR": -100}}
    f = run(items, snapshot=snap)
    m = f["months"][0]
    assert (m["in_try"], m["out_try"], m["net_try"], m["balance_try"]) == (None, None, None, None)
    assert "EUR" in f["short_cash"]["amounts"] and f["short_cash"]["amount_try"] is None
    assert f["short_cash"]["month"] == "2026-12"


def test_try_conversion_uses_buy_for_in_sell_for_out():
    rates = {"date": "2026-12-06", "EUR": {"buy": 35, "sell": 36}}
    items = [item("receivable", 10, "2026-12-20", "EUR"), item("payable", 10, "2026-12-21", "EUR")]
    m = run(items, rates=rates)["months"][0]
    assert (m["in_try"], m["out_try"], m["net_try"]) == (350.0, 360.0, -10.0)


def test_due_soon_covers_payables_and_recurring():
    items = [item("payable", 50, "2026-12-21"), item("payable", 60, "2026-12-22"), item("receivable", 9, "2026-12-10")]
    f = run(items, costs=[cost(100, 10, "2026-01-01")])
    assert f["due_soon"]["totals"] == {"TRY": 150.0}
    assert {i["kind"] for i in f["due_soon"]["items"]} == {"payable", "recurring"}


def test_snapshot_stale():
    assert run(snapshot={"as_of": "2026-11-06", "amounts": {}})["snapshot_stale"] is True
    assert run(snapshot={"as_of": "2026-11-08", "amounts": {}})["snapshot_stale"] is False
    assert run()["snapshot_stale"] is False


def test_overdue_payable_is_on_the_pay_list():
    late = item("payable", 100, "2026-11-27", id="late")  # 10 days overdue
    soon = item("payable", 50, "2026-12-10", id="soon")
    far = item("payable", 70, "2027-02-01", id="far")
    f = run(items=[soon, far, late], costs=[cost(30, 9, "2026-12-01")])
    rows = f["due_soon"]["items"]
    assert [(r.get("id") or r["name"], r["overdue"]) for r in rows] == [("late", True), ("Kira", False), ("soon", False)]
    assert f["due_soon"]["totals"] == {"TRY": 180.0}
