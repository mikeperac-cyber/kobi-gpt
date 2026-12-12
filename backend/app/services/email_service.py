"""Outbound email through Resend's HTTPS API (https://resend.com/docs/api-reference/emails/send-email).

Only outreach_service calls this, and only after the producer approved the message or quote.
"""
import base64
import hashlib
import hmac
import re

import httpx

from app.core.config import get_settings

RESEND_URL = "https://api.resend.com/emails"


def display_name(company_name: str) -> str:
    """'<Firma> via KOBİ-GPT', safe inside a quoted From header."""
    name = " ".join(re.sub(r'["<>\\]+', " ", company_name or "").split())[:60].strip()
    return f"{name} via KOBİ-GPT" if name else "KOBİ-GPT"


class ResendProvider:
    name = "resend"

    async def send(self, to: str, subject: str, body: str, *, sender_name: str, reply_to: str | None,
                   key: str, attachments: list[tuple[str, bytes]] | None = None) -> str:
        s = get_settings()
        payload = {"from": f'"{sender_name}" <{s.email_from}>', "to": [to], "subject": subject, "text": body}
        if reply_to:
            payload["reply_to"] = [reply_to]  # buyer replies land in the producer's own inbox
        if re.fullmatch(r"[A-Za-z0-9_-]{1,256}", key):  # Resend's allowed tag characters
            payload["tags"] = [{"name": "kobi_ref", "value": key}]  # comes back in webhooks: which row this was
        if attachments:
            payload["attachments"] = [{"filename": f, "content": base64.b64encode(b).decode()} for f, b in attachments]
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(RESEND_URL, json=payload, headers={
                "Authorization": f"Bearer {s.resend_api_key}",
                "Idempotency-Key": key})  # a retried approve never sends twice
        r.raise_for_status()
        return r.json().get("id", "")


def configured_provider() -> ResendProvider | None:
    s = get_settings()
    if s.email_provider == "resend" and s.resend_api_key and s.email_from:
        return ResendProvider()
    return None


def verify_webhook(secret: str, msg_id: str, timestamp: str, signatures: str, body: bytes,
                   now: float, tolerance_s: int = 300) -> bool:
    """Resend signs webhooks the Svix way: base64 HMAC-SHA256 of "<id>.<timestamp>.<body>" with the decoded
    whsec_ secret; the header holds space-separated "v1,<sig>" entries. Old timestamps are refused (replays)."""
    try:
        if abs(now - int(timestamp)) > tolerance_s:
            return False
        key = base64.b64decode(secret.removeprefix("whsec_"))
    except (ValueError, TypeError):
        return False
    want = base64.b64encode(hmac.new(key, f"{msg_id}.{timestamp}.".encode() + body, hashlib.sha256).digest()).decode()
    return any(hmac.compare_digest(want, s.partition(",")[2]) for s in signatures.split() if s.startswith("v1,"))
