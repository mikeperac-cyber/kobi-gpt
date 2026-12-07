import pytest

from app.core.clock import tr_today
from tests.helpers import load_kb_json


@pytest.fixture
async def _rates(db):
    await db.logistics_rates.insert_many(load_kb_json("logistics_rates"))


def code(r):
    return r.json()["detail"]["code"]


def item(**over):
    return {"kind": "receivable", "counterparty": "Müller GmbH", "amount": 1000, "currency": "EUR",
            "due_date": "2027-01-10", **over}


async def add(c, **over):
    r = await c.post("/api/cash/items", json=item(**over))
    assert r.status_code == 201, r.text
    return r.json()


async def won_lead(c, value=5000, cur="EUR"):
    r = await c.post("/api/leads", json={"company_name": "Müller GmbH", "country": "DE", "contact_name": "Hans",
                                         "source_note": "fair"})
    lid = r.json()["id"]
    r = await c.patch(f"/api/leads/{lid}", json={"status": "won", "deal_value": value, "deal_currency": cur})
    assert r.status_code == 200, r.text
    return lid


async def sent_quote(p, payment_terms="advance_30_70", approve=True):
    c = p["client"]
    lid = (await c.post("/api/leads", json={"company_name": "Müller GmbH", "country": "DE", "contact_name": "Hans",
                                            "source_note": "fair"})).json()["id"]
    r = await c.post("/api/quotes", json={"lead_id": lid, "product_id": p["product"]["id"], "quantity": 500,
                                          "unit_price": 20.0, "currency": "EUR", "incoterm": "EXW",
                                          "payment_terms": payment_terms, "valid_until": "2099-12-31"})
    assert r.status_code == 201, r.text
    q = r.json()
    assert q["total"] == 10000.0
    if approve:
        assert (await c.post(f"/api/quotes/{q['id']}/approve")).status_code == 200
    return q["id"], lid


async def test_create_list_and_pay(producer):
    c = (await producer("Ayse"))["client"]
    it = await add(c)
    assert it["status"] == "open" and it["remaining"] == 1000.0 and it["source"] == "manual"
    r = await c.post(f"/api/cash/items/{it['id']}/payments", json={"date": "2026-12-07", "amount": 400})
    assert r.status_code == 200 and r.json()["remaining"] == 600.0 and r.json()["status"] == "partly_paid"
    assert [x["id"] for x in (await c.get("/api/cash/items")).json()] == [it["id"]]
    r = await c.post(f"/api/cash/items/{it['id']}/payments", json={"date": "2026-12-07", "amount": 600})
    assert r.json()["status"] == "paid"
    assert (await c.get("/api/cash/items")).json() == []  # closed hidden by default
    assert len((await c.get("/api/cash/items?include_closed=1")).json()) == 1
    r = await c.delete(f"/api/cash/items/{it['id']}/payments/0")
    assert r.json()["remaining"] == 400.0
    assert code(await c.delete(f"/api/cash/items/{it['id']}/payments/5")) == "payment_not_found"


async def test_list_sorted_and_filtered_by_kind(producer):
    c = (await producer("Ayse"))["client"]
    await add(c, due_date="2027-03-01")
    await add(c, due_date="2027-01-01")
    await add(c, kind="payable", category="rent", due_date="2027-02-01")
    assert [i["due_date"] for i in (await c.get("/api/cash/items")).json()] == ["2027-01-01", "2027-02-01", "2027-03-01"]
    assert len((await c.get("/api/cash/items?kind=payable")).json()) == 1


async def test_overpayment_rejected(producer):
    c = (await producer("Ayse"))["client"]
    it = await add(c)
    r = await c.post(f"/api/cash/items/{it['id']}/payments", json={"date": "2026-12-07", "amount": 1000.01})
    assert r.status_code == 422 and code(r) == "overpayment"
    assert (await c.get("/api/cash/items")).json()[0]["remaining"] == 1000.0


async def test_cancel_blocks_payment_and_can_reopen(producer):
    c = (await producer("Ayse"))["client"]
    it = await add(c)
    r = await c.patch(f"/api/cash/items/{it['id']}", json={"cancelled": True})
    assert r.json()["status"] == "cancelled"
    r = await c.post(f"/api/cash/items/{it['id']}/payments", json={"date": "2026-12-07", "amount": 1})
    assert r.status_code == 409 and code(r) == "item_cancelled"
    assert (await c.patch(f"/api/cash/items/{it['id']}", json={"cancelled": False})).json()["status"] == "open"


async def test_amount_below_paid_rejected(producer):
    c = (await producer("Ayse"))["client"]
    it = await add(c)
    await c.post(f"/api/cash/items/{it['id']}/payments", json={"date": "2026-12-07", "amount": 400})
    r = await c.put(f"/api/cash/items/{it['id']}", json=item(amount=300))
    assert r.status_code == 422 and code(r) == "amount_below_paid"
    r = await c.put(f"/api/cash/items/{it['id']}", json=item(amount=500))
    assert r.status_code == 200 and r.json()["remaining"] == 100.0


async def test_other_company_gets_404(producer):
    a, b = await producer("Ayse"), await producer("Bora")
    it = await add(a["client"])
    c = b["client"]
    assert (await c.put(f"/api/cash/items/{it['id']}", json=item())).status_code == 404
    assert (await c.post(f"/api/cash/items/{it['id']}/payments",
                         json={"date": "2026-12-07", "amount": 1})).status_code == 404
    assert (await c.patch(f"/api/cash/items/{it['id']}", json={"cancelled": True})).status_code == 404
    assert (await c.get("/api/cash/items")).json() == []


async def test_validation(producer):
    c = (await producer("Ayse"))["client"]
    assert (await c.post("/api/cash/items", json=item(amount=0))).status_code == 422
    assert (await c.post("/api/cash/items", json=item(currency="GBP"))).status_code == 422


async def test_forecast_endpoint_shape(producer):
    c = (await producer("Ayse"))["client"]
    today = tr_today()
    r = await c.put("/api/cash/snapshot", json={"as_of": today.isoformat(), "amounts": {"TRY": 1000}})
    assert r.status_code == 200
    await add(c, kind="payable", category="supplier", amount=1500, currency="TRY", due_date=today.isoformat())
    r = await c.get("/api/cash/forecast")
    assert r.status_code == 200
    f = r.json()
    assert len(f["months"]) == 3 and f["rates"] is None
    assert f["short_cash"]["month"] == today.strftime("%Y-%m")
    assert f["snapshot"] == {"as_of": today.isoformat(), "amounts": {"TRY": 1000.0}}
    assert f["possible"] == {"deals": [], "quotes": []}


async def test_snapshot_validation(producer):
    c = (await producer("Ayse"))["client"]
    r = await c.put("/api/cash/snapshot", json={"as_of": "2099-01-01", "amounts": {"TRY": 1}})
    assert r.status_code == 422 and code(r) == "invalid_as_of"
    r = await c.put("/api/cash/snapshot", json={"as_of": "2026-01-01", "amounts": {"GBP": 1}})
    assert r.status_code == 422
    assert (await c.get("/api/cash/forecast")).json()["snapshot"] is None


async def test_from_deal(producer):
    c = (await producer("Ayse"))["client"]
    lid = await won_lead(c)
    poss = (await c.get("/api/cash/forecast")).json()["possible"]["deals"]
    assert poss == [{"lead_id": lid, "company_name": "Müller GmbH", "deal_value": 5000, "deal_currency": "EUR"}]
    r = await c.post(f"/api/cash/from-deal/{lid}", json={"due_date": "2027-02-01"})
    assert r.status_code == 201
    assert (r.json()["amount"], r.json()["currency"], r.json()["source"]) == (5000, "EUR", "deal")
    r = await c.post(f"/api/cash/from-deal/{lid}", json={"due_date": "2027-02-01"})
    assert r.status_code == 409 and code(r) == "already_created"
    assert (await c.get("/api/cash/forecast")).json()["possible"]["deals"] == []


async def test_from_deal_requires_won(producer):
    c = (await producer("Ayse"))["client"]
    lid = (await c.post("/api/leads", json={"company_name": "X", "country": "DE", "contact_name": "H",
                                            "source_note": "fair"})).json()["id"]
    r = await c.post(f"/api/cash/from-deal/{lid}", json={"due_date": "2027-02-01"})
    assert r.status_code == 409 and code(r) == "not_won"


async def test_from_quote_splits_30_70(producer, _rates):
    p = await producer("Ayse")
    c = p["client"]
    qid, lid = await sent_quote(p)
    poss = (await c.get("/api/cash/forecast")).json()["possible"]["quotes"]
    assert [(x["quote_id"], x["lead_id"], x["total"]) for x in poss] == [(qid, lid, 10000.0)]
    r = await c.post(f"/api/cash/from-quote/{qid}", json={"due_dates": ["2027-01-10"]})
    assert r.status_code == 422 and code(r) == "due_dates_mismatch"
    r = await c.post(f"/api/cash/from-quote/{qid}", json={"due_dates": ["2027-01-10", "2027-03-10"]})
    assert r.status_code == 201
    assert [i["amount"] for i in r.json()] == [3000.0, 7000.0]
    assert [i["description"] for i in r.json()] == ["Peşinat %30", "Bakiye %70"]
    assert r.json()[0]["source"] == "quote" and r.json()[0]["lead_id"] == lid
    r = await c.post(f"/api/cash/from-quote/{qid}", json={"due_dates": ["2027-01-10", "2027-03-10"]})
    assert r.status_code == 409 and code(r) == "already_created"
    assert (await c.get("/api/cash/forecast")).json()["possible"]["quotes"] == []


async def test_from_quote_single_share_and_draft(producer, _rates):
    p = await producer("Ayse")
    c = p["client"]
    qid, _ = await sent_quote(p, "lc")
    r = await c.post(f"/api/cash/from-quote/{qid}", json={"due_dates": ["2027-01-10"]})
    assert r.status_code == 201 and [i["amount"] for i in r.json()] == [10000.0]
    p2 = await producer("Bora")
    qid2, _ = await sent_quote(p2, approve=False)
    r = await p2["client"].post(f"/api/cash/from-quote/{qid2}", json={"due_dates": ["2027-01-10", "2027-03-10"]})
    assert r.status_code == 409 and code(r) == "quote_not_sent"


async def test_recurring_crud_and_end_date_validation(producer):
    c = (await producer("Ayse"))["client"]
    body = {"name": "Kira", "category": "rent", "amount": 20000, "currency": "TRY", "cadence": "monthly",
            "day_of_month": 1, "start_date": "2027-01-01"}
    r = await c.post("/api/cash/recurring", json={**body, "end_date": "2026-12-31"})
    assert r.status_code == 422 and code(r) == "invalid_end_date"
    r = await c.post("/api/cash/recurring", json=body)
    assert r.status_code == 201
    rid = r.json()["id"]
    r = await c.put(f"/api/cash/recurring/{rid}", json={**body, "amount": 25000})
    assert r.status_code == 200 and r.json()["amount"] == 25000
    assert len((await c.get("/api/cash/recurring")).json()) == 1
    assert (await c.delete(f"/api/cash/recurring/{rid}")).status_code == 204
    assert (await c.get("/api/cash/recurring")).json() == []
    assert (await c.delete(f"/api/cash/recurring/{rid}")).status_code == 404


async def test_foreign_lead_id_rejected_on_create_and_update(producer):
    a, b = await producer("Ayse"), await producer("Bora")
    lid = await won_lead(a["client"])
    c = b["client"]
    assert (await c.post("/api/cash/items", json=item(lead_id=lid))).status_code == 404
    mine = await add(c)
    assert (await c.put(f"/api/cash/items/{mine['id']}", json=item(lead_id=lid))).status_code == 404
    assert (await a["client"].post("/api/cash/items", json=item(lead_id=lid))).status_code == 201


async def test_put_without_lead_id_keeps_deal_link(producer):
    c = (await producer("Ayse"))["client"]
    lid = await won_lead(c)
    it = (await c.post(f"/api/cash/from-deal/{lid}", json={"due_date": "2027-02-01"})).json()
    r = await c.put(f"/api/cash/items/{it['id']}", json=item(amount=5000, due_date="2027-03-01"))
    assert r.status_code == 200
    assert (r.json()["lead_id"], r.json()["source"], r.json()["source_ref"]) == (lid, "deal", lid)
    assert (await c.get("/api/cash/forecast")).json()["possible"]["deals"] == []


async def test_stale_write_gets_conflict_retry(producer, db, monkeypatch):
    from app.routers import cash

    c = (await producer("Ayse"))["client"]
    it = await add(c)
    real = cash._item

    async def stale(item_id, company):  # another request pays 400 right after this one read the item
        doc = await real(item_id, company)
        monkeypatch.setattr(cash, "_item", real)  # fire once
        await c.post(f"/api/cash/items/{item_id}/payments", json={"date": "2026-12-07", "amount": 400})
        return doc

    monkeypatch.setattr(cash, "_item", stale)
    r = await c.patch(f"/api/cash/items/{it['id']}", json={"cancelled": True})
    assert r.status_code == 409 and code(r) == "conflict_retry"
    monkeypatch.setattr(cash, "_item", real)
    r = (await c.get("/api/cash/items")).json()[0]
    assert r["remaining"] == 600.0 and r["status"] == "partly_paid"  # the stale write changed nothing


async def test_stale_payment_delete_cannot_remove_wrong_payment(producer, monkeypatch):
    from app.routers import cash

    c = (await producer("Ayse"))["client"]
    it = await add(c)
    for amt in (100, 200):
        await c.post(f"/api/cash/items/{it['id']}/payments", json={"date": "2026-12-07", "amount": amt})
    real = cash._item

    async def stale(item_id, company):
        doc = await real(item_id, company)
        monkeypatch.setattr(cash, "_item", real)  # fire once
        await c.delete(f"/api/cash/items/{item_id}/payments/0")  # a second tab deletes the first payment
        return doc

    monkeypatch.setattr(cash, "_item", stale)
    r = await c.delete(f"/api/cash/items/{it['id']}/payments/0")
    assert r.status_code == 409 and code(r) == "conflict_retry"
    monkeypatch.setattr(cash, "_item", real)
    assert (await c.get("/api/cash/items")).json()[0]["remaining"] == 800.0  # only the 100 payment is gone


async def test_odd_total_split_sums_exactly(producer, db, _rates):
    p = await producer("Ayse")
    c = p["client"]
    qid, _ = await sent_quote(p)
    await db.quotes.update_one({}, {"$set": {"total": 999.99}})
    r = await c.post(f"/api/cash/from-quote/{qid}", json={"due_dates": ["2027-01-10", "2027-03-10"]})
    amounts = [i["amount"] for i in r.json()]
    assert amounts == [300.0, 699.99] and round(sum(amounts), 2) == 999.99


async def _won(c, lid, value=5000):
    r = await c.patch(f"/api/leads/{lid}", json={"status": "won", "deal_value": value, "deal_currency": "EUR"})
    assert r.status_code == 200, r.text


async def test_deal_then_quote_counts_one_sale(producer, _rates):
    p = await producer("Ayse")
    c = p["client"]
    qid, lid = await sent_quote(p)
    await _won(c, lid)
    poss = (await c.get("/api/cash/forecast")).json()["possible"]
    assert len(poss["deals"]) == 1 and len(poss["quotes"]) == 1  # both are only possible until one becomes a receivable
    assert (await c.post(f"/api/cash/from-deal/{lid}", json={"due_date": "2027-02-01"})).status_code == 201
    r = await c.post(f"/api/cash/from-quote/{qid}", json={"due_dates": ["2027-01-10", "2027-03-10"]})
    assert r.status_code == 409 and code(r) == "already_created"
    assert (await c.get("/api/cash/forecast")).json()["possible"] == {"deals": [], "quotes": []}


async def test_quote_then_deal_counts_one_sale(producer, _rates):
    p = await producer("Ayse")
    c = p["client"]
    qid, lid = await sent_quote(p)
    await _won(c, lid)
    r = await c.post(f"/api/cash/from-quote/{qid}", json={"due_dates": ["2027-01-10", "2027-03-10"]})
    assert r.status_code == 201
    r = await c.post(f"/api/cash/from-deal/{lid}", json={"due_date": "2027-02-01"})
    assert r.status_code == 409 and code(r) == "already_created"
    assert (await c.get("/api/cash/forecast")).json()["possible"] == {"deals": [], "quotes": []}


async def test_payment_in_future_rejected(producer):
    c = (await producer("Ayse"))["client"]
    it = await add(c)
    r = await c.post(f"/api/cash/items/{it['id']}/payments", json={"date": "2099-01-01", "amount": 10})
    assert r.status_code == 422 and code(r) == "payment_in_future"
    assert r.json()["detail"]["message_key"] == "errors.payment_in_future"
    r = await c.post(f"/api/cash/items/{it['id']}/payments", json={"date": tr_today().isoformat(), "amount": 10})
    assert r.status_code == 200
