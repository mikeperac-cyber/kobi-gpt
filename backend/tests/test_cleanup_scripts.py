import pytest

from app.seed.clear_markets import clear_markets
from app.seed.delete_demo import ExpectMismatch, delete_demo


async def _company(db, name: str, *, demo: bool, admin_owner: bool = False) -> str:
    owner = (await db.users.insert_one({"email": f"{name}@x.test", "is_admin": admin_owner})).inserted_id
    cid = str((await db.companies.insert_one({"name": name, "owner_id": str(owner),
                                              **({"is_demo_company": True} if demo else {})})).inserted_id)
    await db.markets.insert_one({"company_id": cid, "country_code": "DE"})
    await db.storefronts.insert_one({"company_id": cid, "slug": f"s-{name}"})
    lead = (await db.leads.insert_one({"company_id": cid, "is_demo": demo, "company_name": "Buyer"})).inserted_id
    await db.messages.insert_one({"company_id": cid, "lead_id": str(lead)})
    return cid


async def _counts(db) -> dict:
    return {c: await db[c].count_documents({}) for c in ("users", "companies", "markets", "storefronts", "leads", "messages")}


async def test_delete_demo_dry_run_changes_nothing(db):
    await _company(db, "demo", demo=True)
    await _company(db, "real", demo=False)
    before = await _counts(db)
    report = await delete_demo(db, yes=False, expect=None)
    assert report["companies"] == ["demo"] and report["deleted"] is False
    assert report["rows"]["leads"] == 1 and report["users"] == 1
    assert await _counts(db) == before


async def test_delete_demo_removes_only_demo_companies(db):
    await _company(db, "demo", demo=True)
    real = await _company(db, "real", demo=False)
    admin = (await db.users.insert_one({"email": "admin@x.test", "is_admin": True})).inserted_id
    report = await delete_demo(db, yes=True, expect=1)
    assert report["deleted"] is True and report["remaining"] == 0
    assert [c["name"] async for c in db.companies.find({})] == ["real"]
    assert {u["email"] async for u in db.users.find({})} == {"real@x.test", "admin@x.test"}
    for coll in ("markets", "storefronts", "leads", "messages"):
        assert [d["company_id"] async for d in db[coll].find({})] == [real]
    assert await db.users.find_one({"_id": admin})


async def test_delete_demo_needs_the_expected_count(db):
    await _company(db, "demo", demo=True)
    for expect in (None, 2):
        with pytest.raises(ExpectMismatch):
            await delete_demo(db, yes=True, expect=expect)
    assert await db.companies.count_documents({}) == 1


async def test_delete_demo_keeps_an_admin_owner(db):
    await _company(db, "demo", demo=True, admin_owner=True)
    report = await delete_demo(db, yes=True, expect=1)
    assert report["users_kept"] == ["demo@x.test"]
    assert await db.companies.count_documents({}) == 0 and await db.users.count_documents({}) == 1


async def test_delete_demo_removes_stray_demo_leads(db):
    real = await _company(db, "real", demo=False)
    lead = (await db.leads.insert_one({"company_id": real, "is_demo": True})).inserted_id
    await db.messages.insert_one({"company_id": real, "lead_id": str(lead)})
    await db.quotes.insert_one({"company_id": real, "lead_id": str(lead)})
    report = await delete_demo(db, yes=True, expect=0)
    assert report["stray_demo_leads"] == 1
    assert await db.leads.count_documents({"is_demo": True}) == 0
    assert await db.messages.count_documents({}) == 1 and await db.quotes.count_documents({}) == 0


async def test_delete_demo_twice_finds_nothing(db):
    await _company(db, "demo", demo=True)
    await delete_demo(db, yes=True, expect=1)
    report = await delete_demo(db, yes=True, expect=0)
    assert report["companies"] == [] and report["stray_demo_leads"] == 0


async def test_clear_markets(db):
    await _company(db, "a", demo=False)
    await _company(db, "b", demo=False)
    assert await clear_markets(db, yes=False) == {"markets": 2, "deleted": 0}
    assert await db.markets.count_documents({}) == 2
    assert await clear_markets(db, yes=True) == {"markets": 2, "deleted": 2}
    assert await db.markets.count_documents({}) == 0 and await db.storefronts.count_documents({}) == 2
    assert await clear_markets(db, yes=True) == {"markets": 0, "deleted": 0}


async def test_clear_markets_keeps_a_market_chosen_after_the_deploy(db):
    from app.core.markets import set_market
    await _company(db, "old", demo=False)  # an old Germany row, written before the deploy
    new = str((await db.companies.insert_one({"name": "new"})).inserted_id)
    await set_market(db, new, "FR")  # a producer chose France after the deploy, before the script ran
    assert await clear_markets(db, yes=False) == {"markets": 1, "deleted": 0}
    assert await clear_markets(db, yes=True) == {"markets": 1, "deleted": 1}
    assert [m["country_code"] for m in await db.markets.find({}).to_list(None)] == ["FR"]
