"""The app's UI languages live in one list each side; the UI language never changes what buyers read."""
import json
import re
import typing
from pathlib import Path

from app.models.auth import UI_LANGUAGES, LanguageIn
from app.models.storefront import SiteConfig
from app.services.outreach_service import OPT_OUT_LINES
from tests.test_outreach_market import FR
from tests.test_quotes import _rates, lead as make_lead  # noqa: F401  (_rates: autouse fixture)

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"
HARD_CODED = re.compile(r"""'tr'\s*\|\s*'en'|\[\s*'tr',\s*'en'\s*\]""")


def test_backend_ui_languages_come_from_one_constant():
    assert UI_LANGUAGES == ("tr", "en")
    assert typing.get_args(LanguageIn.model_fields["ui_language"].annotation) == UI_LANGUAGES
    assert typing.get_args(SiteConfig.model_fields["review_language"].annotation) == UI_LANGUAGES


def test_frontend_lists_ui_languages_only_in_languages_ts():
    assert re.search(r"UI_LANGUAGES = \['tr', 'en'\] as const", (FRONTEND / "i18n" / "languages.ts").read_text(encoding="utf-8"))
    offenders = [str(f.relative_to(FRONTEND)) for f in FRONTEND.rglob("*.ts*")
                 if f.name != "languages.ts" and HARD_CODED.search(f.read_text(encoding="utf-8"))]
    assert offenders == []


async def test_english_ui_still_writes_french_to_a_french_buyer(producer, fake_llm):
    p = await producer("Ali")
    assert (await p["client"].patch("/api/auth/me", json={"ui_language": "en"})).json()["ui_language"] == "en"
    fake_llm.responses = lambda pr: json.dumps(FR if "outreach_first_contact" in pr else {"text": "Hello"})
    lid = await make_lead(p, "FR")
    m = (await p["client"].post(f"/api/leads/{lid}/draft", json={})).json()
    assert m["language"] == "fr" and m["body"].endswith(OPT_OUT_LINES["fr"])
