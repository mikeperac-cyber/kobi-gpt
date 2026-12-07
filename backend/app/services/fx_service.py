"""TCMB daily EUR/USD rates, cached once per day in `fx_rates` with last-known-rate fallback."""
import logging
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
    async with httpx.AsyncClient(timeout=5) as c:
        r = await c.get(TCMB_URL)
        r.raise_for_status()
        return r.content


async def get_rates(db, today: date) -> dict | None:
    newest = await db.fx_rates.find_one({}, {"_id": 0}, sort=[("date", -1)])
    if newest and newest.get("fetched_on") == today.isoformat():
        return newest
    try:
        doc = {**parse_tcmb(await _fetch()), "fetched_on": today.isoformat()}
        await db.fx_rates.update_one({"date": doc["date"]}, {"$set": doc}, upsert=True)
        return doc
    except Exception as e:
        log.warning("TCMB rate fetch failed, using cache: %s", e)
        return newest
