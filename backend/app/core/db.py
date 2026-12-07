from app.core.config import get_settings

_db = None


def get_db():
    global _db
    if _db is None:
        url = get_settings().database_url
        if url.startswith("mongomock://"):  # dev-only in-memory mode, data is lost on restart
            from mongomock_motor import AsyncMongoMockClient

            _db = AsyncMongoMockClient()["kobigpt"]
        elif url.startswith(("postgresql://", "postgres://")):
            from app.core.pgstore import PgDatabase

            _db = PgDatabase(url)
        else:
            raise ValueError("DATABASE_URL must start with postgresql:// or mongomock://")
    return _db


def set_db(db) -> None:
    global _db
    _db = db


async def close_db() -> None:
    global _db
    from app.core.pgstore import PgDatabase

    db, _db = _db, None  # reset first: a store is bound to the event loop that first used it
    if isinstance(db, PgDatabase):
        await db.close()


async def ensure_indexes(db) -> None:
    await db.users.create_index("email", unique=True)
    await db.companies.create_index("owner_id", unique=True)
    await db.storefronts.create_index("slug", unique=True)
    await db.storefront_stats.create_index([("storefront_id", 1), ("week", 1)], unique=True)
    await db.storefronts.create_index([("company_id", 1), ("country", 1)], unique=True)
    await db.classifications.create_index("product_id", unique=True)
    await db.leads.create_index([("company_id", 1), ("created_at", -1)])
    await db.verifications.create_index([("company_id", 1), ("status", 1)])
    await db.business_pulses.create_index([("company_id", 1), ("created_at", -1)])
    await db.fx_rates.create_index("date", unique=True)
    await db.money_items.create_index([("company_id", 1), ("due_date", 1)])
    await db.recurring_costs.create_index("company_id")
