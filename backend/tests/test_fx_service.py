from datetime import date

import pytest

from app.services import fx_service

XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<Tarih_Date Tarih="06.12.2026" Date="12/06/2026" Bulten_No="2026/230">
  <Currency CrossOrder="0" Kod="USD" CurrencyCode="USD"><ForexBuying>32.1</ForexBuying><ForexSelling>32.2</ForexSelling></Currency>
  <Currency CrossOrder="9" Kod="EUR" CurrencyCode="EUR"><ForexBuying>35.1</ForexBuying><ForexSelling>35.2</ForexSelling></Currency>
</Tarih_Date>"""


def test_parse_tcmb():
    assert fx_service.parse_tcmb(XML) == {
        "date": "2026-12-06", "EUR": {"buy": 35.1, "sell": 35.2}, "USD": {"buy": 32.1, "sell": 32.2},
    }


def test_parse_tcmb_missing_currency():
    with pytest.raises(ValueError):
        fx_service.parse_tcmb(XML.replace(b'Kod="EUR"', b'Kod="GBP"'))


async def test_fetches_once_per_day(db, monkeypatch):
    calls = []

    async def fake_fetch():
        calls.append(1)
        return XML

    monkeypatch.setattr(fx_service, "_fetch", fake_fetch)
    first = await fx_service.get_rates(db, date(2026, 12, 7))
    second = await fx_service.get_rates(db, date(2026, 12, 7))
    assert len(calls) == 1
    assert first["EUR"]["buy"] == second["EUR"]["buy"] == 35.1
    assert "_id" not in first and "_id" not in second


async def test_fetch_fails_uses_last_cache(db):
    await db.fx_rates.insert_one({"date": "2026-12-05", "fetched_on": "2026-12-05",
                                  "EUR": {"buy": 1.0, "sell": 1.1}, "USD": {"buy": 2.0, "sell": 2.1}})
    rates = await fx_service.get_rates(db, date(2026, 12, 7))  # autouse fixture makes _fetch raise
    assert rates["date"] == "2026-12-05" and "_id" not in rates


async def test_no_cache_and_fetch_fails_returns_none(db):
    assert await fx_service.get_rates(db, date(2026, 12, 7)) is None
