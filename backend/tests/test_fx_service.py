import asyncio
import time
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


TODAY = date(2026, 12, 7)
STALE = {"date": "2026-12-05", "fetched_on": "2026-12-05", "EUR": {"buy": 1.0, "sell": 1.1}, "USD": {"buy": 2.0, "sell": 2.1}}


async def test_refresh_stores_and_returns_doc(db, monkeypatch):
    async def fake_fetch():
        return XML

    monkeypatch.setattr(fx_service, "_fetch", fake_fetch)
    doc = await fx_service.refresh_rates(db, TODAY)
    assert doc["EUR"]["buy"] == 35.1 and doc["fetched_on"] == "2026-12-07"
    stored = await db.fx_rates.find_one({"date": "2026-12-06"})
    assert stored["USD"]["sell"] == 32.2


async def test_refresh_failure_returns_none(db):
    assert await fx_service.refresh_rates(db, TODAY) is None  # autouse fixture makes _fetch raise
    assert await db.fx_rates.count_documents({}) == 0


async def test_stale_cache_returned_immediately_one_background_refresh(db, monkeypatch):
    await db.fx_rates.insert_one(dict(STALE))
    calls, gate = [], asyncio.Event()

    async def slow_fetch():
        calls.append(1)
        await gate.wait()
        return XML

    monkeypatch.setattr(fx_service, "_fetch", slow_fetch)
    first = await asyncio.wait_for(fx_service.get_rates(db, TODAY), 1)  # fetch is blocked: must not wait for it
    second = await fx_service.get_rates(db, TODAY)
    assert first["date"] == second["date"] == "2026-12-05" and "_id" not in first
    gate.set()
    await fx_service._drain()
    assert len(calls) == 1
    fresh = await fx_service.get_rates(db, TODAY)  # (c) the refresh landed: the new doc is served, no more fetches
    assert fresh["date"] == "2026-12-06" and fresh["EUR"]["buy"] == 35.1
    await fx_service._drain()
    assert len(calls) == 1


async def test_failed_refresh_not_retried_within_15_minutes(db, monkeypatch):
    calls = []

    async def failing_fetch():
        calls.append(1)
        raise RuntimeError("down")

    monkeypatch.setattr(fx_service, "_fetch", failing_fetch)
    assert await fx_service.get_rates(db, TODAY) is None
    await fx_service._drain()
    assert await fx_service.get_rates(db, TODAY) is None
    await fx_service._drain()
    assert len(calls) == 1
    monkeypatch.setattr(fx_service, "_failed_at", time.monotonic() - fx_service.RETRY_AFTER - 1)
    await fx_service.get_rates(db, TODAY)
    await fx_service._drain()
    assert len(calls) == 2


async def test_cache_fetched_today_starts_no_refresh(db, monkeypatch):
    await db.fx_rates.insert_one({**STALE, "fetched_on": "2026-12-07"})
    calls = []

    async def fake_fetch():
        calls.append(1)
        return XML

    monkeypatch.setattr(fx_service, "_fetch", fake_fetch)
    assert (await fx_service.get_rates(db, TODAY))["date"] == "2026-12-05"
    await fx_service._drain()
    assert calls == []


async def test_no_cache_and_fetch_fails_returns_none(db):
    assert await fx_service.get_rates(db, TODAY) is None
    await fx_service._drain()


async def test_failure_log_shows_exception_type(db, monkeypatch, caplog):
    import httpx

    async def timeout():
        raise httpx.ReadTimeout("")  # str() of it is empty

    monkeypatch.setattr(fx_service, "_fetch", timeout)
    assert await fx_service.refresh_rates(db, TODAY) is None
    assert "ReadTimeout" in caplog.text


async def test_aclose_cancels_in_flight_refresh(db, monkeypatch):
    gate = asyncio.Event()

    async def slow():
        await gate.wait()
        return XML

    monkeypatch.setattr(fx_service, "_fetch", slow)
    await fx_service.get_rates(db, TODAY)
    task = fx_service._task
    assert task and not task.done()
    await fx_service.aclose()
    assert task.cancelled() and fx_service._task is None
