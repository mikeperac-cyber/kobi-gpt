"""Guards: no Germany default and no demo-company code may come back."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP, FRONTEND, E2E = ROOT / "backend" / "app", ROOT / "frontend" / "src", ROOT / "frontend" / "e2e"
ONE_TIME_SCRIPTS = {"delete_demo.py", "clear_markets.py"}  # they must name what they delete


def _hits(base: Path, globs: tuple[str, ...], pattern: str, skip=frozenset()) -> list[str]:
    rx = re.compile(pattern)
    return [f"{f.relative_to(ROOT)}:{n}" for g in globs for f in base.rglob(g) if f.name not in skip
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if rx.search(line)]


def test_no_de_literal_in_routers_or_services():
    assert _hits(APP / "routers", ("*.py",), r"""["']DE["']""") == []
    assert _hits(APP / "services", ("*.py",), r"""["']DE["']""") == []


def test_no_german_only_language_rule_in_the_frontend():
    assert _hits(FRONTEND, ("*.ts", "*.tsx"), r"""\[\s*'DE',\s*'AT',\s*'CH'""") == []


def test_no_demo_company_code_left():
    names = r"is_demo|demo_service|list_demo_companies|DemoGuide|DemoBadge|demo_whatsapp|demo_llm_timeout"
    assert _hits(APP, ("*.py",), names, skip=ONE_TIME_SCRIPTS) == []
    assert _hits(FRONTEND, ("*.ts", "*.tsx"), names) == []
    assert _hits(E2E, ("*.ts",), r"resetDemo|demo\.local|/api/demo/|demo12345") == []  # the end-to-end tests too
    assert not (APP / "routers" / "demo.py").exists() and not (FRONTEND / "pages" / "demo").exists()


def test_ui_text_does_not_promise_german():
    # "Almanya"/"Germany" as a named example is fine; "Almanca"/"German" as the page's language is not
    assert _hits(FRONTEND / "i18n", ("*.json",), r"\bAlman(ca)?\b|\bGerman\b") == []
