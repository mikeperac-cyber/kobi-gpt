import re
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import BaseModel, ValidationError

from app.core.markets import MARKETS, CountryCode, company_market, market_language, require_market

COUNTRIES_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "data" / "countries.ts"


def test_markets_match_the_frontend_country_list():
    block = re.search(r"EXPORT_COUNTRIES = \[(.*?)\]", COUNTRIES_TS.read_text(encoding="utf-8"), re.S).group(1)
    assert set(MARKETS) == set(re.findall(r"'([A-Z]{2})'", block))


@pytest.mark.parametrize("code,lang", [
    ("DE", "de"), ("AT", "de"), ("CH", "de"), ("FR", "fr"), ("NL", "nl"), ("US", "en"), ("GB", "en"),
    ("AU", "en"), ("CA", "en"), ("AE", "ar"), ("SA", "ar"), ("EG", "ar"), ("MA", "ar"), ("BR", "pt"),
    ("MX", "es"), ("ES", "es"), ("JP", "ja"), ("fr", "fr"), ("BE", "fr"), ("KZ", "ru"),
])
def test_market_language(code, lang):
    assert market_language(code) == lang


@pytest.mark.parametrize("code", ["XX", "", None])
def test_market_language_falls_back_to_english(code):
    assert market_language(code) == "en"


class _In(BaseModel):
    country_code: CountryCode


def test_country_code_is_normalized_and_checked():
    assert _In(country_code=" fr ").country_code == "FR"
    for bad in ("XX", "", "DEU", "Global"):
        with pytest.raises(ValidationError):
            _In(country_code=bad)


async def test_company_market_is_none_until_set(db):
    assert await company_market(db, "c1") is None
    await db.markets.insert_one({"company_id": "c1", "country_code": "FR"})
    assert await company_market(db, "c1") == "FR"
    assert await company_market(db, "c2") is None  # another company's market is not yours


async def test_require_market_refuses_with_market_unset(db):
    with pytest.raises(HTTPException) as e:
        await require_market(db, "c1")
    assert e.value.status_code == 409
    assert e.value.detail == {"code": "market_unset", "message_key": "errors.market_unset"}
    await db.markets.insert_one({"company_id": "c1", "country_code": "JP"})
    assert await require_market(db, "c1") == "JP"
