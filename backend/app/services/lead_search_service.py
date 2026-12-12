"""Tavily web search + page extraction for the lead finder, with business-only contact filters."""
import asyncio
import logging
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.core.db import get_db
from app.core.text import EMAIL_ANY, normalize_phone
from app.services.llm_service import LLMError

log = logging.getLogger(__name__)
BASE = "https://api.tavily.com"


class SearchError(LLMError):  # an LLMError so agent_steps.run_ai_step treats a failed search as a fallback
    ...


EXCLUDED_DOMAINS: tuple[str, ...] = (
    "linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com", "youtube.com", "tiktok.com",
    "pinterest.com", "reddit.com", "wikipedia.org", "amazon.com", "amazon.de", "ebay.com", "ebay.de",
    "alibaba.com", "aliexpress.com", "made-in-china.com", "indiamart.com", "globalsources.com", "tradeindia.com",
    "europages.com", "europages.de", "wlw.de", "kompass.com", "yellowpages.com", "gelbeseiten.de",
)
ROLE_LOCALPARTS: frozenset[str] = frozenset(
    "info sales export import purchasing purchase procurement buying einkauf vertrieb verkauf kontakt contact "
    "office hello mail order orders enquiries inquiries trade handel commercial achat achats ventas compras "
    "acquisti vendite inkoop verkoop satis".split()
)

_http: httpx.AsyncClient | None = None


def _client() -> httpx.AsyncClient:
    global _http
    if _http is None:
        _http = httpx.AsyncClient()
    return _http


async def aclose() -> None:
    global _http
    if _http is not None:
        await _http.aclose()
        _http = None


def domain_of(url: str) -> str:
    try:
        host = (urlparse(url if "//" in url else f"//{url}").hostname or "").lower()
    except ValueError:
        return ""
    host = host[4:] if host.startswith("www.") else host
    return host if "." in host else ""


# marketplaces, B2B directories, trade-data and dictionary sites on any country domain (amazon.ae, ebay.ie, de.shein.com): never buyers
EXCLUDED_NAMES: frozenset[str] = frozenset(
    "amazon ebay etsy ubuy aliexpress alibaba temu shein walmart wish zalando otto kaufland trendyol hepsiburada "
    "zauba volza panjiva importgenius tradeatlas importyeti reverso linguee dict leo "
    "wlw europages kompass industrystock lieferanten faire".split()
)


def excluded(domain: str) -> bool:
    return (domain.endswith(".tr") or any(domain == d or domain.endswith("." + d) for d in EXCLUDED_DOMAINS)
            or not EXCLUDED_NAMES.isdisjoint(domain.split(".")[:-1]))


def _related(a: str, b: str) -> bool:
    return a == b or a.endswith("." + b) or b.endswith("." + a)


def role_emails(text: str, site_domain: str) -> list[str]:
    out: list[str] = []
    for raw in EMAIL_ANY.findall(text or ""):
        email = raw.lower()
        local, _, dom = email.rpartition("@")
        first = re.sub(r"\d+", "", re.split(r"[.\-_+]", local)[0])
        if first in ROLE_LOCALPARTS and _related(dom, site_domain) and email not in out:
            out.append(email)
    return out


# a number counts only when a phone label stands right before it ("Telefax" and "Fax" never match)
_PHONE = re.compile(r"(?<![a-z])(?:tel|phone|telefon|téléphone|teléfono|telefono|whatsapp|fon)\b\.?\s*:?\s*"
                    r"(\+?[\d ()./-]{7,}\d)", re.I)


def company_phones(text: str) -> list[str]:
    out: list[str] = []
    for m in _PHONE.finditer(text or ""):
        try:
            phone = normalize_phone(m.group(1))
        except ValueError:
            continue
        if phone not in out:
            out.append(phone)
    return out


async def _post(path: str, body: dict, timeout: float = 20) -> dict:
    key = get_settings().tavily_api_key
    try:
        r = await _client().post(
            f"{BASE}{path}", json=body, headers={"Authorization": f"Bearer {key}"}, timeout=timeout
        )
    except httpx.HTTPError as e:
        raise SearchError(f"{type(e).__name__}: {e}") from e
    if not 200 <= r.status_code < 300:
        raise SearchError(f"{r.status_code}: {r.text[:300]}")
    try:
        data = r.json()
    except ValueError as e:
        raise SearchError(f"non-JSON response: {r.text[:200]}") from e
    if not isinstance(data, dict):
        raise SearchError(f"unexpected response shape: {r.text[:200]}")
    return data


def _require_key() -> None:
    if not get_settings().tavily_api_key:
        raise SearchError("TAVILY_API_KEY is not configured")


async def _log_run(run_type: str, company_id: str, summary: str, output: str, start: float, error: str | None) -> None:
    try:
        await get_db().agent_runs.insert_one({
            "type": run_type, "company_id": company_id, "input_summary": summary[:300], "output": output[:4000],
            "status": "error" if error else "ok", "duration_ms": int((time.perf_counter() - start) * 1000),
            "error": error, "created_at": datetime.now(timezone.utc),
        })
    except Exception:  # logging must never mask the real result or error
        log.exception("failed to write agent_runs")


async def search(queries: list[str], *, company_id: str, max_results: int = 10) -> list[dict]:
    start, error, results = time.perf_counter(), None, []
    try:
        _require_key()  # inside the try: a missing key is logged in agent_runs like any other failure
        replies = await asyncio.gather(
            *(
                _post("/search", {
                    "query": q, "search_depth": "basic", "max_results": max_results,
                    "include_raw_content": "text", "exclude_domains": list(EXCLUDED_DOMAINS),
                })
                for q in queries
            ),
            return_exceptions=True,
        )
        ok = [r for r in replies if not isinstance(r, BaseException)]
        if not ok:
            raise SearchError(f"all {len(queries)} searches failed: {replies[0] if replies else 'no queries'}")
        seen: set[str] = set()
        for reply in ok:
            for item in reply.get("results", []):
                url = item.get("url") or ""
                dom = domain_of(url)
                if not dom or dom in seen or excluded(dom):
                    continue
                seen.add(dom)
                content = item.get("content") or ""
                results.append({
                    "url": url, "domain": dom, "title": item.get("title") or "", "snippet": content[:500],
                    "text": (item.get("raw_content") or content)[:6000],
                })
        return results
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
        raise
    finally:
        await _log_run("lead_search", company_id, f"queries: {queries}", ", ".join(r["domain"] for r in results),
                       start, error)


async def extract(urls: list[str], *, company_id: str) -> dict[str, str]:
    start, error, out = time.perf_counter(), None, {}
    try:
        _require_key()  # inside the try: a missing key is logged in agent_runs like any other failure
        # concurrent batches, 20 s HTTP cap (Tavily's own timeout 15 s) so extract fits the AI step's time budget
        replies = await asyncio.gather(
            *(_post("/extract", {"urls": urls[i:i + 20], "extract_depth": "basic", "format": "text", "timeout": 15}, 20)
              for i in range(0, len(urls), 20)),
            return_exceptions=True,
        )
        ok = [r for r in replies if not isinstance(r, BaseException)]
        if replies and not ok:
            raise SearchError(f"all {len(replies)} extract batches failed: {replies[0]}")
        for data in ok:
            for item in data.get("results", []):
                if item.get("url") and item.get("raw_content"):
                    out[item["url"]] = item["raw_content"][:6000]
        return out
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
        raise
    finally:
        await _log_run("lead_extract", company_id, f"{len(urls)} urls", ", ".join(out), start, error)
