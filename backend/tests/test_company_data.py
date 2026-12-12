import re
from pathlib import Path

import pytest
from bson import ObjectId

from app.services.company_data import COMPANY_COLLECTIONS, NOT_COMPANY, OTHER_KEYS, company_counts, wipe_company, wipe_user

APP = Path(__file__).resolve().parents[1] / "app"
# `db.leads.find(...)`, `get_db().leads.find(...)`, `db["leads"]`; the store's own modules are not collection users
USE = re.compile(r"(?:\bdb|get_db\(\))\.([a-z_]+)\.|\bdb\[\"([a-z_]+)\"\]")


def collections_used_by_the_app() -> set[str]:
    names = set()
    for f in APP.rglob("*.py"):
        if f.name in ("pgstore.py", "db.py"):
            continue
        for a, b in USE.findall(f.read_text(encoding="utf-8")):
            names.add(a or b)
    return names


def test_every_collection_the_code_uses_is_classified():
    """A new collection must be listed as company data (wiped with the company) or as not company data."""
    known = set(COMPANY_COLLECTIONS) | set(OTHER_KEYS) | NOT_COMPANY
    assert collections_used_by_the_app() - known == set()
    assert not set(COMPANY_COLLECTIONS) & NOT_COMPANY


async def _company_with_everything(db, name: str) -> dict:
    owner = (await db.users.insert_one({"email": f"{name}@x.test", "is_admin": False})).inserted_id
    company = {"name": name, "owner_id": str(owner)}
    company["_id"] = (await db.companies.insert_one(dict(company))).inserted_id
    cid = str(company["_id"])
    pid = str((await db.products.insert_one({"company_id": cid, "name_tr": "x"})).inserted_id)
    sid = str((await db.storefronts.insert_one({"company_id": cid, "slug": f"s-{name}"})).inserted_id)
    for coll in COMPANY_COLLECTIONS:
        if coll not in ("products", "storefronts"):
            await db[coll].insert_one({"company_id": cid, **({"product_id": pid} if coll == "classifications" else {})})
    await db.readiness_reports.insert_one({"product_id": pid})  # an old report keyed only by product
    await db.storefront_stats.insert_one({"storefront_id": sid, "week": "2026-W50", "views": 3})
    return company


async def test_wipe_company_removes_only_that_company(db):
    gone, kept = await _company_with_everything(db, "gone"), await _company_with_everything(db, "kept")
    before = await company_counts(db, gone)
    assert before["products"] == 1 and before["readiness_reports"] == 2 and before["storefront_stats"] == 1
    deleted = await wipe_company(db, gone)
    assert deleted == before
    assert sum((await company_counts(db, gone)).values()) == 0
    assert await db.companies.find_one({"_id": gone["_id"]}) is None
    assert await company_counts(db, kept) == before  # the other company is untouched
    assert await db.companies.find_one({"_id": kept["_id"]})


async def test_wipe_company_also_removes_saved_searches_pulses_and_stats(db):
    """Account deletion used to leave these behind."""
    c = await _company_with_everything(db, "c")
    await wipe_company(db, c)
    for coll in ("saved_searches", "business_pulses", "storefront_stats"):
        assert await db[coll].count_documents({}) == 0


async def test_wipe_user_deletes_uploads_and_the_user(db, tmp_path, monkeypatch):
    from app.services import storage_service
    storage_service.set_root(tmp_path)
    url = await storage_service.get_storage().save(b"x", "products")
    uid = (await db.users.insert_one({"email": "u@x.test", "is_admin": False})).inserted_id
    await db.uploads.insert_one({"url": url, "user_id": str(uid)})
    assert await wipe_user(db, await db.users.find_one({"_id": uid})) == 1
    assert await db.users.count_documents({}) == 0 and await db.uploads.count_documents({}) == 0
    assert not (tmp_path / url.removeprefix("/uploads/")).exists()


async def test_wipe_user_refuses_an_admin(db):
    uid = (await db.users.insert_one({"email": "a@x.test", "is_admin": True})).inserted_id
    with pytest.raises(ValueError):
        await wipe_user(db, await db.users.find_one({"_id": uid}))
    assert await db.users.find_one({"_id": ObjectId(uid)})
