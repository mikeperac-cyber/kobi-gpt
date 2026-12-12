"""One-time: delete the demo companies (is_demo_company: true) and everything they own.

    python -m app.seed.delete_demo                     # dry run: lists companies and row counts, deletes nothing
    python -m app.seed.delete_demo --yes --expect 3    # deletes, only if exactly 3 demo companies are found
Only companies flagged is_demo_company are touched. An admin owner, or an owner who also owns a real company,
is kept. Stray leads flagged is_demo (and their messages and quotes) are deleted too. Safe to run twice."""
import argparse
import asyncio
import json
import sys

from bson import ObjectId

from app.core.db import close_db, get_db
from app.services.company_data import company_counts, wipe_company, wipe_user


class ExpectMismatch(RuntimeError):
    """--yes was given but --expect does not match what the dry run would list."""


async def delete_demo(db, *, yes: bool, expect: int | None) -> dict:
    companies = await db.companies.find({"is_demo_company": True}).to_list(None)
    rows: dict[str, int] = {}
    for c in companies:
        for coll, n in (await company_counts(db, c)).items():
            rows[coll] = rows.get(coll, 0) + n
    owners = [u for c in companies if (u := await db.users.find_one({"_id": ObjectId(c["owner_id"])}))]
    demo_ids = {str(c["_id"]) for c in companies}
    stray = [lead async for lead in db.leads.find({"is_demo": True}) if lead.get("company_id") not in demo_ids]
    report = {"companies": [c.get("name") for c in companies], "rows": rows,
              "users": sum(1 for u in owners if not u.get("is_admin")),
              "users_kept": [u["email"] for u in owners if u.get("is_admin")],
              "stray_demo_leads": len(stray), "deleted": False}
    if not yes:
        return report
    if expect != len(companies):  # the operator must have read the dry run
        raise ExpectMismatch(f"found {len(companies)} demo companies, --expect says {expect}")
    for c in companies:
        await wipe_company(db, c)
    for u in owners:
        # never an admin; never someone who still owns a real company
        if not u.get("is_admin") and not await db.companies.find_one({"owner_id": str(u["_id"])}):
            await wipe_user(db, u)
    lids = [str(lead["_id"]) for lead in stray]
    for coll in ("messages", "quotes"):
        await db[coll].delete_many({"lead_id": {"$in": lids}})
    await db.leads.delete_many({"_id": {"$in": [lead["_id"] for lead in stray]}})
    report["deleted"] = True
    report["remaining"] = await db.companies.count_documents({"is_demo_company": True})
    return report


async def _main(yes: bool, expect: int | None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # company names are Turkish; the Windows console is cp1252
    try:
        print(json.dumps(await delete_demo(get_db(), yes=yes, expect=expect), ensure_ascii=False, indent=2))
    finally:
        await close_db()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="really delete (default: dry run)")
    ap.add_argument("--expect", type=int, help="with --yes: the number of demo companies the dry run listed")
    a = ap.parse_args()
    asyncio.run(_main(a.yes, a.expect))
