"""Onboarding takes any supported market, or none ("Sonra seçeceğim"); never a silent Germany."""
import pytest

from tests.conftest import onboarding_payload


async def _onboard(client, db, market):
    r = await client.post("/api/auth/register", json={"name": "Ali", "email": "ali@firma.com", "password": "password123",
                                                     "kvkk_consent": True})
    await db.uploads.insert_one({"url": "/uploads/products/a.webp", "user_id": r.json()["id"]})
    payload = onboarding_payload()
    if market == "omit":
        payload.pop("market")
    else:
        payload["market"] = {"country_code": market}
    return await client.post("/api/onboarding", json=payload)


async def test_onboarding_with_france_sets_french(client, db):
    r = await _onboard(client, db, "fr")
    assert r.status_code == 201 and r.json()["market"] == {"country_code": "FR"}
    row = await db.markets.find_one({})
    assert row["country_code"] == "FR" and row["languages"] == ["fr", "en"]
    assert (await client.get("/api/market")).json() == {"country_code": "FR"}


@pytest.mark.parametrize("market", [None, "omit"])
async def test_onboarding_can_skip_the_market(client, db, market):
    r = await _onboard(client, db, market)
    assert r.status_code == 201 and r.json()["market"] == {"country_code": None}
    assert await db.markets.count_documents({}) == 0
    assert (await client.get("/api/market")).json() == {"country_code": None}


async def test_onboarding_rejects_an_unknown_market(client, db):
    r = await _onboard(client, db, "XX")
    assert r.status_code == 422 and await db.companies.count_documents({}) == 0
