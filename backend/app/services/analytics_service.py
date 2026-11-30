"""Cookieless storefront analytics: one counter per storefront per ISO week. No IP, cookie or visitor id is stored."""
import re
from datetime import datetime, timedelta, timezone

from app.core.clock import TR

_BOT = re.compile(r"bot|crawl|spider|slurp|preview|facebookexternalhit|whatsapp|telegram|headless|curl|python|wget", re.I)


def is_bot(user_agent: str | None) -> bool:
    return not user_agent or bool(_BOT.search(user_agent))


def week_key(dt: datetime) -> str:
    y, w, _ = dt.astimezone(TR).isocalendar()
    return f"{y}-W{w:02d}"


async def record_view(db, storefront_id: str, now: datetime | None = None) -> None:
    await db.storefront_stats.update_one({"storefront_id": storefront_id, "week": week_key(now or datetime.now(timezone.utc))},
                                         {"$inc": {"views": 1}}, upsert=True)


async def weekly(db, storefront_id: str, company_id: str, weeks: int = 8, now: datetime | None = None) -> list[dict]:
    """Oldest first. rfqs = buyer requests from the storefront form that week; conversion is null without views."""
    now = now or datetime.now(timezone.utc)
    keys = [week_key(now - timedelta(weeks=i)) for i in range(weeks - 1, -1, -1)]
    views = {d["week"]: d["views"] async for d in db.storefront_stats.find({"storefront_id": storefront_id, "week": {"$in": keys}})}
    rfqs: dict[str, int] = {}
    since = now - timedelta(weeks=weeks)
    async for lead in db.leads.find({"company_id": company_id, "source": "rfq", "created_at": {"$gte": since}}, {"created_at": 1}):
        at = lead["created_at"] if lead["created_at"].tzinfo else lead["created_at"].replace(tzinfo=timezone.utc)
        rfqs[week_key(at)] = rfqs.get(week_key(at), 0) + 1
    out = []
    for k in keys:
        v, r = views.get(k, 0), rfqs.get(k, 0)
        out.append({"week": k, "views": v, "rfqs": r, "conversion_pct": round(100 * r / v, 1) if v else None})
    return out
