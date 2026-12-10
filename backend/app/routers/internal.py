"""Calls from our own GitHub Actions timer, guarded by CRON_SECRET (hidden when it is not set)."""
import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Header, HTTPException

from app.core.config import get_settings
from app.core.db import get_db
from app.services.saved_search_service import run_one_due

router = APIRouter(prefix="/internal")


@router.post("/weekly-search")
async def weekly_search(x_cron_secret: str = Header(default="")):
    secret = get_settings().cron_secret
    if not secret:
        raise HTTPException(404, {"code": "not_found", "message_key": "errors.not_found"})
    if not hmac.compare_digest(x_cron_secret.encode(), secret.encode()):
        raise HTTPException(403, {"code": "forbidden", "message_key": "errors.forbidden"})
    return await run_one_due(get_db(), datetime.now(timezone.utc))
