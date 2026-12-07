"""TCMB daily EUR/USD rates, cached once per day in `fx_rates` with last-known-rate fallback."""
import asyncio
import logging
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime

import httpx

log = logging.getLogger(__name__)

TCMB_URL = "https://www.tcmb.gov.tr/kurlar/today.xml"


def parse_tcmb(xml: bytes) -> dict:
    root = ET.fromstring(xml)
    if root.get("Date"):
        day = datetime.strptime(root.get("Date"), "%m/%d/%Y").date()
    else:
        day = datetime.strptime(root.get("Tarih"), "%d.%m.%Y").date()
    out: dict = {"date": day.isoformat()}
    for code in ("EUR", "USD"):
        cur = root.find(f"Currency[@Kod='{code}']")
        if cur is None:
            raise ValueError(f"{code} missing in TCMB response")
        out[code] = {"buy": float(cur.findtext("ForexBuying")), "sell": float(cur.findtext("ForexSelling"))}
    return out


async def _fetch() -> bytes:
    async with httpx.AsyncClient(timeout=20) as c:  # slow (~9 s seen), but never on a request path: see get_rates
        r = await c.get(TCMB_URL)
        r.raise_for_status()
        return r.content


async def refresh_rates(db, today: date) -> dict | None:
    """Fetch today's TCMB rates and store them (upsert by rate date). None when the fetch or parse fails."""
    try:
        doc = {**parse_tcmb(await _fetch()), "fetched_on": today.isoformat()}
        await db.fx_rates.update_one({"date": doc["date"]}, {"$set": doc}, upsert=True)
        return doc
    except Exception as e:
        log.warning("TCMB rate fetch failed: %r", e)  # %r: httpx timeouts have an empty str()
        return None


_task: asyncio.Task | None = None  # the one refresh in flight; the reference keeps it from being garbage-collected
_failed_at: float | None = None  # time.monotonic() of the last failed refresh
RETRY_AFTER = 15 * 60


async def _refresh(db, today: date) -> None:
    global _failed_at
    _failed_at = None if await refresh_rates(db, today) else time.monotonic()


def _start_refresh(db, today: date) -> None:
    global _task
    if _task and not _task.done():
        return
    if _failed_at is not None and time.monotonic() - _failed_at < RETRY_AFTER:
        return
    _task = asyncio.create_task(_refresh(db, today))


async def get_rates(db, today: date) -> dict | None:
    """The newest cached rates, immediately. A cache not fetched today triggers a background refresh; no request waits on TCMB."""
    newest = await db.fx_rates.find_one({}, {"_id": 0}, sort=[("date", -1)])
    if not newest or newest.get("fetched_on") != today.isoformat():
        _start_refresh(db, today)
    return newest


async def _drain() -> None:
    """Wait for the in-flight refresh (tests)."""
    if _task:
        await asyncio.wait([_task])


async def aclose() -> None:
    """Cancel any in-flight refresh and forget failures (shutdown, tests)."""
    global _task, _failed_at
    if _task and not _task.done():
        _task.cancel()
        await asyncio.wait([_task])
    _task, _failed_at = None, None
