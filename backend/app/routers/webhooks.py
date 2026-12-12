"""Delivery reports from the email service. Signed by Resend; nothing here can send or approve anything.

Every signed event is stored (by svix-id) and answered 200. An event whose row has not landed yet stays stored and
unapplied, and is applied right after the row's final write. Answering errors instead would make Resend retry, and
repeated failures can disable the endpoint."""
import json
import re
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Request, Response
from pymongo.errors import DuplicateKeyError

from app.core.config import get_settings
from app.core.db import get_db
from app.services.email_service import verify_webhook
from app.services.outreach_service import EMAIL_EVENTS, apply_pending_events, event_details

router = APIRouter(prefix="/webhooks")
OUR_REF = re.compile(r"(message|quote)-[0-9a-f]{24}")  # the kobi_ref tag set when the app sent the email


@router.post("/resend", include_in_schema=False)
async def resend_event(request: Request):
    secret = get_settings().resend_webhook_secret.strip()
    if not secret:
        return Response(status_code=404)
    body, h = await request.body(), request.headers  # the raw bytes: re-serialised JSON would not match the signature
    svix_id = h.get("svix-id", "")
    if not verify_webhook(secret, svix_id, h.get("svix-timestamp", ""), h.get("svix-signature", ""), body,
                          time.time()):
        return Response(status_code=401)
    try:
        event = json.loads(body)
    except ValueError:
        return Response(status_code=400)
    if not isinstance(event, dict):
        return Response(status_code=400)
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    tags = data.get("tags") if isinstance(data.get("tags"), dict) else {}  # webhooks send tags as an object
    ref, email_id = str(tags.get("kobi_ref") or ""), data.get("email_id")
    ours = event.get("type") in EMAIL_EVENTS and bool(OUR_REF.fullmatch(ref)) and isinstance(email_id, str) and email_id
    try:
        await get_db().webhook_events.insert_one({
            "_id": svix_id, "type": str(event.get("type"))[:60], "ref": ref[:80] or None,
            "email_id": str(email_id)[:120] if email_id else None, "event_at": str(event.get("created_at") or "")[:40],
            "data": event_details(data), "applied": False if ours else None, "at": datetime.now(timezone.utc)})
    except DuplicateKeyError:
        return Response(status_code=200)  # Resend re-sent an event we already have
    if ours:
        await apply_pending_events(get_db(), ref)
    return Response(status_code=200)
