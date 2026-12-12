import pytest

from app.core.config import get_settings
from app.core.security import verify_password
from app.seed import seed
from app.services import storage_service


@pytest.fixture
def seeded_env(monkeypatch, tmp_path):
    monkeypatch.setenv("SEED_PASSWORD", "demo-pass-123")
    get_settings.cache_clear()
    storage_service.set_root(tmp_path)
    yield tmp_path
    storage_service.set_root(None)


async def test_seed_is_idempotent(db, seeded_env):
    first = await seed(db)
    assert first == await seed(db)
    assert await db.users.count_documents({}) == 1


async def test_seed_makes_only_the_admin_and_no_companies(db, seeded_env):
    await seed(db)
    admin = await db.users.find_one({})
    assert admin["is_admin"] and verify_password("demo-pass-123", admin["password_hash"])
    for coll in ("companies", "products", "markets", "leads", "storefronts"):
        assert await db[coll].count_documents({}) == 0, coll


async def test_seed_requires_password(db, monkeypatch, tmp_path):
    monkeypatch.setenv("SEED_PASSWORD", "")
    get_settings.cache_clear()
    storage_service.set_root(tmp_path)
    try:
        with pytest.raises(RuntimeError):
            await seed(db)
    finally:
        storage_service.set_root(None)


async def test_kb_ids_exact(db, seeded_env):
    await seed(db)
    assert {r["id"] async for r in db.kb_rules.find()} == {f"R{i}" for i in range(1, 16)}
    assert {r["id"] async for r in db.kb_incentives.find()} == {f"I{i}" for i in range(1, 10)}
    assert {r["id"] async for r in db.kb_hs_codes.find()} == {
        "0802.51", "0802.52", "2008.19", "6302.60", "6207.91", "6208.91", "7318.15", "7318.16"}


async def test_kb_records_bilingual(db, seeded_env):
    await seed(db)
    pairs = {"kb_rules": ["title", "summary", "what_to_do", "documents"],
             "kb_incentives": ["name", "summary", "what_to_do"], "kb_hs_codes": ["description"]}
    for coll, fields in pairs.items():
        async for r in db[coll].find():
            assert r["verified"] is False and r["last_verified"] is None
            for f in fields:
                assert r[f"{f}_tr"] and r[f"{f}_en"], (r["id"], f)
            assert coll == "kb_hs_codes" or r["source_url"].startswith("https://")


async def test_kb_constraints(db, seeded_env):
    await seed(db)
    r = {x["id"]: x async for x in db.kb_rules.find()}
    assert r["R1"]["country"] is None and r["R1"]["side"] == "TR"
    assert all(r[f"R{i}"]["country"] == "DE" for i in range(2, 16))
    assert r["R3"]["hs_prefixes"] == ["0802", "2008"] and r["R9"]["channel"] == "b2c"
    assert [k for k, v in r.items() if v["structural_use"]] == ["R15"]
    assert r["R11"]["sectors"] == ["tekstil", "diger"] and r["R6"]["level"] == "önerilen"
    i = {x["id"]: x async for x in db.kb_incentives.find()}
    assert i["I5"]["sectors"] == ["tekstil"] and i["I8"]["stages"] == ["finansman", "ilk_ihracat"]
    assert {x["provider"] for x in i.values()} <= {"Ticaret Bakanlığı", "KOSGEB", "Türk Eximbank", "TİM"}


async def test_logistics_rates(db, seeded_env):
    await seed(db)
    rates = {r["key"]: r async for r in db.logistics_rates.find()}
    assert set(rates) == {"packaging_pct", "ltl_bands", "ftl", "courier"}
    assert rates["ftl"]["truck_capacity_kg"] == 24000 and len(rates["ltl_bands"]["bands"]) == 3
    assert all(r["label_tr"].startswith("ÖRNEK") for r in rates.values())


async def test_no_storefronts_seeded(db, seeded_env):
    await seed(db)
    assert await db.storefronts.count_documents({}) == 0


async def test_reseed_updates_kb_text_but_keeps_verification(db, seeded_env):
    await seed(db)
    when = "2026-01-01"
    await db.kb_rules.update_one({"id": "R7"}, {"$set": {"summary_tr": "ESKİ", "verified": True, "last_verified": when}})
    await seed(db)
    r = await db.kb_rules.find_one({"id": "R7"})
    assert r["summary_tr"] != "ESKİ" and r["verified"] is True and r["last_verified"] == when

