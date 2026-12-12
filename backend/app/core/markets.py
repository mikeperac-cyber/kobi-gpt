"""Target markets: the countries a company can sell to, and the language its buyer-facing text is written in.

A company has one market or none. There is no default: with no market set, market-dependent features refuse
to run (require_market). This language is for buyers (storefront, outreach, quotes, ads, trade documents) only;
the app's own UI language is the producer's choice and never follows the market."""
from datetime import datetime, timezone
from typing import Annotated

from fastapi import HTTPException
from pydantic import AfterValidator, BeforeValidator

# ISO-2 code -> the market's main business language. Same codes as frontend/src/data/countries.ts EXPORT_COUNTRIES.
# Countries with several languages get the most common business one: BE fr (Brussels and Wallonia B2B),
# CH de, CA en, IL he, KZ ru, MA/DZ/TN ar (French is also common there).
MARKETS: dict[str, str] = {
    "DE": "de", "AT": "de", "CH": "de", "FR": "fr", "BE": "fr", "NL": "nl", "IT": "it", "ES": "es",
    "GB": "en", "PL": "pl", "RO": "ro", "BG": "bg", "GR": "el", "SE": "sv", "DK": "da",
    "AE": "ar", "SA": "ar", "QA": "ar", "KW": "ar", "IQ": "ar", "EG": "ar", "MA": "ar", "DZ": "ar", "TN": "ar",
    "IL": "he", "NG": "en", "ZA": "en",
    "US": "en", "CA": "en", "MX": "es", "BR": "pt", "CL": "es",
    "AZ": "az", "GE": "ka", "KZ": "ru", "RU": "ru", "UA": "uk",
    "CN": "zh", "JP": "ja", "KR": "ko", "IN": "en", "AU": "en",
}


def market_language(code: str | None) -> str:
    """The buyer-facing language for a market; English when the market is unknown or unset."""
    return MARKETS.get((code or "").upper(), "en")


# shortcut: the bundled Noto Sans has no Arabic, Hebrew, Georgian or CJK letters, so PDFs and ad images for
# those markets are English; add those Noto fonts (Arabic and Hebrew also need right-to-left shaping) to lift it.
_NO_FONT = {"ar", "he", "ka", "zh", "ja", "ko"}


def drawn_language(code: str | None) -> str:
    """The market language for text we draw into a PDF or an image; English where our font has no letters."""
    lang = market_language(code)
    return "en" if lang in _NO_FONT else lang


def _known(code: str) -> str:
    if code not in MARKETS:
        raise ValueError("unknown_country")
    return code


# API input type: " fr " -> "FR"; anything not in MARKETS is a 422
CountryCode = Annotated[str, BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
                        AfterValidator(_known)]


async def company_market(db, cid: str) -> str | None:
    """The company's target market, or None when it has not chosen one."""
    row = await db.markets.find_one({"company_id": cid})
    return (row or {}).get("country_code") or None


async def require_market(db, cid: str) -> str:
    """The company's market, or 409 market_unset: the UI then asks "Hedef pazarınızı seçin"."""
    code = await company_market(db, cid)
    if not code:
        raise HTTPException(409, {"code": "market_unset", "message_key": "errors.market_unset"})
    return code


async def set_market(db, cid: str, code: str | None) -> None:
    """Sets the company's one market (code from CountryCode), or clears it with None."""
    if not code:
        await db.markets.delete_many({"company_id": cid})
        return
    langs = list(dict.fromkeys([market_language(code), "en"]))  # US -> ["en"]
    await db.markets.update_one({"company_id": cid}, {"$set": {  # chosen_at: clear_markets spares rows the producer chose
        "country_code": code, "languages": langs, "status": "active", "chosen_at": datetime.now(timezone.utc)}}, upsert=True)


def text_language(lang: str, available) -> str:
    """Ready-made text (templates, PDF labels) exists in a few languages only: `lang` when it has one, else English."""
    return lang if lang in available else "en"
