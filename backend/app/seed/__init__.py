import json
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings
from app.core.db import ensure_indexes
from app.core.security import hash_password

DATA = Path(__file__).parent / "data"


def _load(name: str):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


async def _upsert_kb(coll, records: list[dict]) -> None:
    for rec in records:
        # verified/last_verified only on insert so a re-run never undoes an admin's verification
        await coll.update_one({"id": rec["id"]}, {"$set": rec, "$setOnInsert": {"verified": False, "last_verified": None}},
                              upsert=True)


async def _ensure_admin(db, email: str, password: str, now) -> None:
    if not await db.users.find_one({"email": email}):
        await db.users.insert_one({"email": email, "password_hash": hash_password(password), "name": "Admin", "is_admin": True,
                                   "ui_language": "tr", "created_at": now, "kvkk_consent_at": now})


async def seed(db) -> dict[str, int]:
    s = get_settings()
    if not s.seed_password:
        raise RuntimeError("SEED_PASSWORD is not set; refusing to seed the admin account")
    await ensure_indexes(db)
    # leads stored before is_hot existed would sort below every manual lead (missing < false)
    await db.leads.update_many({"is_hot": {"$exists": False}}, {"$set": {"is_hot": False}})
    now = datetime.now(timezone.utc)
    await _ensure_admin(db, (s.admin_email or "admin@kobi-gpt.local").strip().lower(), s.seed_password, now)
    await _upsert_kb(db.kb_rules, _load("kb_rules"))
    await _upsert_kb(db.kb_incentives, _load("kb_incentives"))
    await _upsert_kb(db.kb_hs_codes, _load("kb_hs_codes"))
    for rate in _load("logistics_rates"):
        await db.logistics_rates.update_one({"key": rate["key"]}, {"$set": rate}, upsert=True)
    names = ["users", "kb_rules", "kb_incentives", "kb_hs_codes", "logistics_rates"]
    return {n: await db[n].count_documents({}) for n in names}
