import base64
import json

import httpx

from app.core.config import get_settings
from app.services import email_service as es


def _env(monkeypatch, **kv):
    for k, v in kv.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()


def test_provider_needs_all_three_settings(monkeypatch):
    _env(monkeypatch, EMAIL_PROVIDER="resend", RESEND_API_KEY="re_test", EMAIL_FROM="")
    assert es.configured_provider() is None
    _env(monkeypatch, EMAIL_FROM="teklif@mail.example.com")
    assert isinstance(es.configured_provider(), es.ResendProvider)
    _env(monkeypatch, EMAIL_PROVIDER="")
    assert es.configured_provider() is None
    get_settings.cache_clear()


def test_display_name_is_header_safe():
    assert es.display_name('Bozkurt "Gıda" <x>\r\nBcc: a@b.c') == "Bozkurt Gıda x Bcc: a@b.c via KOBİ-GPT"
    assert es.display_name("") == "KOBİ-GPT"


async def test_resend_request(monkeypatch):
    _env(monkeypatch, EMAIL_PROVIDER="resend", RESEND_API_KEY="re_test", EMAIL_FROM="teklif@mail.example.com")
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["req"] = req
        return httpx.Response(200, json={"id": "abc"})

    real = httpx.AsyncClient
    monkeypatch.setattr(es.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    out = await es.ResendProvider().send("k@nuss.de", "Hallo", "Text", sender_name="Bozkurt Gıda via KOBİ-GPT",
                                         reply_to="info@bozkurt.com", key="message-1",
                                         attachments=[("Angebot.pdf", b"%PDF-1")])
    req = seen["req"]
    body = json.loads(req.content)
    assert out == "abc" and str(req.url) == es.RESEND_URL
    assert req.headers["Authorization"] == "Bearer re_test" and req.headers["Idempotency-Key"] == "message-1"
    assert body["from"] == '"Bozkurt Gıda via KOBİ-GPT" <teklif@mail.example.com>'
    assert body["to"] == ["k@nuss.de"] and body["reply_to"] == ["info@bozkurt.com"] and body["text"] == "Text"
    assert body["attachments"] == [{"filename": "Angebot.pdf", "content": base64.b64encode(b"%PDF-1").decode()}]
    get_settings.cache_clear()
