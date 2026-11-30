from datetime import datetime, timezone

import httpx

from app.main import create_app
from app.services import analytics_service as an
from tests.test_publish_rfq import _published, rfq

BROWSER = {"user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/605.1.15"}


def test_week_key_uses_istanbul_time():
    # Sunday 22:30 UTC is already Monday 01:30 in Istanbul: next ISO week
    assert an.week_key(datetime(2026, 11, 29, 22, 30, tzinfo=timezone.utc)) == "2026-W49"
    assert an.week_key(datetime(2026, 11, 29, 20, 0, tzinfo=timezone.utc)) == "2026-W48"


def test_is_bot():
    assert an.is_bot(None) and an.is_bot("Googlebot/2.1") and an.is_bot("WhatsApp/2.23") and an.is_bot("python-httpx/0.28")
    assert not an.is_bot(BROWSER["user-agent"])


async def test_views_rfqs_and_conversion(producer, db):
    p, c = await _published(producer, db)
    assert (await c.post("/api/storefronts/mine/publish")).status_code == 200
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://test") as anon:
        for _ in range(4):
            assert (await anon.get("/api/public/storefronts/bozkurt-test", headers=BROWSER)).status_code == 200
        await anon.get("/api/public/storefronts/bozkurt-test", headers={"user-agent": "Googlebot/2.1"})
        assert (await anon.post("/api/public/storefronts/bozkurt-test/rfq", json=rfq())).status_code == 201
    await c.get("/api/public/storefronts/bozkurt-test", headers=BROWSER)  # the owner's own visits do not count
    weeks = (await c.get("/api/storefronts/mine/analytics")).json()["weeks"]
    assert len(weeks) == 8 and weeks[-1]["week"] == an.week_key(datetime.now(timezone.utc))
    assert {k: weeks[-1][k] for k in ("views", "rfqs", "conversion_pct")} == {"views": 4, "rfqs": 1, "conversion_pct": 25.0}
    assert all(w["views"] == 0 and w["conversion_pct"] is None for w in weeks[:-1])
    stats = await db.storefront_stats.find_one({})
    assert set(stats) == {"_id", "storefront_id", "week", "views"}  # nothing about the visitor is stored


async def test_analytics_needs_own_storefront(producer):
    p = await producer("Veli")
    assert (await p["client"].get("/api/storefronts/mine/analytics")).status_code == 404
