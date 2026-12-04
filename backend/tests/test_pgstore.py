import asyncio, pytest
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from app.core.pgstore import changed, normalize_dsn, pool_kwargs, prefilter, PgDatabase
from tests.helpers import pg_test_url

def test_normalize_dsn_strips_channel_binding():
    url = "postgres://u:p@ep-x-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    assert normalize_dsn(url) == "postgresql://u:p@ep-x-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require"

def test_pool_lets_neon_sleep():
    k = pool_kwargs()
    assert k["min_size"] == 0 and k["max_inactive_connection_lifetime"] == 60 and k["statement_cache_size"] == 0

def test_prefilter_narrows_by_id_and_strings_only():
    oid = ObjectId()
    sql, args = prefilter({"_id": oid, "company_id": "c1", "n": {"$gte": 1}})
    assert "id = $1" in sql and "doc->'company_id' @> $2::jsonb" in sql and args == [str(oid), '"c1"']
    assert prefilter({"n": {"$gte": 1}}) == ("TRUE", [])

def test_changed_is_type_strict():
    assert changed({"x": True}, {"x": 1}) and changed({"x": 0}, {"x": False})
    assert changed({"x": 1}, {"x": 1.0}) and changed({"a": [{"x": True}]}, {"a": [{"x": 1}]})
    assert not changed({"a": 1, "b": [1, "x"]}, {"b": [1, "x"], "a": 1})

def test_pg_test_url_refuses_non_test_db(monkeypatch):
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql://u:p@h/neondb")
    with pytest.raises(RuntimeError, match="_test"):
        pg_test_url()

def test_bad_collection_name_rejected():
    with pytest.raises(ValueError):
        PgDatabase("postgresql://u:p@h/x_test")['users"; drop table x;--']

@pytest.fixture
async def pg():
    url = pg_test_url()
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    db = PgDatabase(url)
    await db.truncate_all()
    yield db
    await db.close()

async def test_insert_find_roundtrip_sets_id_on_caller_dict(pg):
    doc = {"company_id": "c1", "name": "Fıstık 🥜"}
    res = await pg.items.insert_one(doc)
    assert doc["_id"] == res.inserted_id
    assert (await pg.items.find_one({"_id": res.inserted_id}))["name"] == "Fıstık 🥜"

async def test_unique_index_raises_duplicate_key(pg):
    await pg.users.create_index("email", unique=True)
    await pg.users.insert_one({"email": "a@x.com"})
    with pytest.raises(DuplicateKeyError):
        await pg.users.insert_one({"email": "a@x.com"})

async def test_cursor_sort_skip_limit_projection(pg):
    await pg.leads.insert_many([{"company_id": "c", "n": i} for i in range(5)])
    docs = await pg.leads.find({"company_id": "c"}, {"n": 1}).sort([("n", -1)]).skip(1).limit(2).to_list(None)
    assert [d["n"] for d in docs] == [3, 2] and set(docs[0]) == {"_id", "n"}

async def test_modified_count_zero_when_unchanged(pg):
    r = await pg.q.insert_one({"status": "sent"})
    res = await pg.q.update_one({"_id": r.inserted_id}, {"$set": {"status": "sent"}})
    assert (res.matched_count, res.modified_count) == (1, 0)

async def test_positional_update_persists(pg):
    r = await pg.jobs.insert_one({"steps": [{"key": "a", "s": 0}, {"key": "b", "s": 0}]})
    await pg.jobs.update_one({"_id": r.inserted_id, "steps.key": "b"}, {"$set": {"steps.$.s": 1}})
    assert [s["s"] for s in (await pg.jobs.find_one({}))["steps"]] == [0, 1]

async def test_concurrent_slot_claim_single_winner(pg):
    r = await pg.jobs.insert_one({"lead_id": None})
    await asyncio.gather(*[pg.jobs.count_documents({}) for _ in range(5)])  # warm the pool so the racers truly overlap
    claims = await asyncio.gather(*[pg.jobs.update_one({"_id": r.inserted_id, "lead_id": None},
                                                       {"$set": {"lead_id": "pending"}}) for _ in range(5)])
    assert sum(c.modified_count for c in claims) == 1 and sum(c.matched_count for c in claims) == 1

async def test_concurrent_inc_upsert_counts_both(pg):
    await pg.storefront_stats.create_index([("storefront_id", 1), ("week", 1)], unique=True)
    f = {"storefront_id": "s1", "week": "2026-W49"}
    await asyncio.gather(*[pg.storefront_stats.count_documents({}) for _ in range(2)])  # warm the pool
    await asyncio.gather(*[pg.storefront_stats.update_one(f, {"$inc": {"views": 1}}, upsert=True) for _ in range(2)])
    assert (await pg.storefront_stats.find_one(f))["views"] == 2

async def test_replace_one_upsert_and_delete(pg):
    await pg.c.replace_one({"product_id": "p"}, {"product_id": "p", "v": 1}, upsert=True)
    await pg.c.replace_one({"product_id": "p"}, {"product_id": "p", "v": 2}, upsert=True)
    assert await pg.c.count_documents({}) == 1 and (await pg.c.find_one({}))["v"] == 2
    assert (await pg.c.delete_many({"product_id": "p"})).deleted_count == 1

async def test_set_changes_bool_to_int(pg):
    r = await pg.t.insert_one({"f": True})
    res = await pg.t.update_one({"_id": r.inserted_id}, {"$set": {"f": 1}})
    got = (await pg.t.find_one({"_id": r.inserted_id}))["f"]
    assert res.modified_count == 1 and got == 1 and type(got) is int
