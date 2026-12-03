import pytest

from app.services.business_service import ledger_row, margin_pct
from tests.conftest import onboarding_payload


def test_margin_pct():
    assert margin_pct(10, 7.5) == 25.0
    assert margin_pct(10, None) is None and margin_pct(None, 5) is None and margin_pct(0, 5) is None
    assert margin_pct(10, 12) == -20.0  # selling below cost is shown, not hidden


def test_ledger_missing_values():
    r = ledger_row({"_id": "x", "name_tr": "A", "unit": "kg", "moq": 1, "price_floor": 9.5, "price_floor_currency": "EUR"})
    assert r["margin_pct"] is None and r["unit_cost"] is None and r["below_floor"] is False
    assert r["floor_margin_pct"] is None and r["currency"] == "EUR"


def test_below_floor():
    assert ledger_row({"_id": "x", "name_tr": "A", "unit": "kg", "moq": 1, "price_floor": 9.5, "list_price": 9})["below_floor"] is True


async def test_ledger_api_own_company_only(producer):
    a = await producer("Aaa")
    body = {**onboarding_payload()["product"], "unit_cost": 6, "list_price": 12}
    r = await a["client"].put(f"/api/products/{a['product']['id']}", json=body)
    assert r.status_code == 200, r.text
    d = (await a["client"].get("/api/business/ledger")).json()
    assert len(d["rows"]) == 1 and d["rows"][0]["margin_pct"] == 50.0
    assert d["missing_cost"] == 0 and d["low_margin"] == 0
    b = await producer("Bbb")
    d = (await b["client"].get("/api/business/ledger")).json()
    assert [r["id"] for r in d["rows"]] == [b["product"]["id"]] and d["missing_cost"] == 1


async def test_product_accepts_and_validates_cost(producer):
    a = await producer("Aaa")
    url, base = f"/api/products/{a['product']['id']}", onboarding_payload()["product"]
    assert (await a["client"].put(url, json={**base, "unit_cost": 0})).status_code == 422
    assert (await a["client"].put(url, json={**base, "unit_cost": None, "list_price": None})).status_code == 200


def test_public_product_strips_private_prices():
    from app.core.serialize import public_product
    out = public_product({"_id": "x", "price_floor": 1, "price_floor_currency": "EUR", "unit_cost": 2, "list_price": 3, "name_tr": "A"})
    assert set(out) == {"id", "name_tr"}


def test_render_prompt_rejects_unit_cost():
    from app.services.llm_service import render_prompt
    with pytest.raises(ValueError):
        render_prompt("next_steps", {"ui_language": "tr", "open_items": [{"unit_cost": 1}]})


def test_leak_check_covers_floor_only():
    from app.services.outreach_service import floors_of
    from app.services.storefront_service import contains_floor
    floors = floors_of([{"price_floor": 9.5, "unit_cost": 10, "list_price": 12}])
    assert floors == [9.5]
    assert not contains_floor("Seit 10 Jahren, 12 Sorten", floors)  # cost/list price are never in prompts: no false positives
    assert contains_floor("Ab 9.5 EUR", floors)
