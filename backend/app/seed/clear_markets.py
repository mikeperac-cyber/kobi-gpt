"""One-time: clear every company's target market (no default market). Storefronts are kept.

    python -m app.seed.clear_markets          # dry run: prints the count, deletes nothing
    python -m app.seed.clear_markets --yes    # deletes every markets row
Run after the deploy that removes the Germany fallbacks. Safe to run twice."""
import argparse
import asyncio
import json

from app.core.db import close_db, get_db


async def clear_markets(db, *, yes: bool) -> dict:
    n = await db.markets.count_documents({})
    deleted = (await db.markets.delete_many({})).deleted_count if yes and n else 0
    return {"markets": n, "deleted": deleted}


async def _main(yes: bool) -> None:
    try:
        print(json.dumps(await clear_markets(get_db(), yes=yes)))
    finally:
        await close_db()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="really delete (default: dry run)")
    asyncio.run(_main(ap.parse_args().yes))
