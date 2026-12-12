# Target Market (Phase 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every company has one target market that is unset by default; nothing falls back to Germany; market-dependent
features refuse to run until a market is set; the demo companies and their data are gone.

**Architecture:** A new `core/markets.py` owns the market list, the market language and the "require a market" gate.
A new `services/company_data.py` owns the list of company-scoped collections, used by account deletion and by two
one-time cleanup scripts (`seed/clear_markets.py`, `seed/delete_demo.py`). The storefront's `de` slot becomes
`local` + `local_lang`, read back-compatibly.

**Tech Stack:** FastAPI, Pydantic v2, pgstore (Motor-style over Postgres JSONB; mongomock in tests), pytest; React,
TypeScript, react-i18next.

**Spec:** `docs/superpowers/specs/2026-12-12-target-market-design.md` (revision 2, approved; plus the two approved calls:
onboarding may skip the market with "Sonra seçeceğim"; a live storefront keeps accepting RFQs while the market is unset).

## Global Constraints

- No default market: never `"DE"`, never a "Global" value. Unset = no `markets` row / `country_code` `null`.
- Blocked while unset (HTTP 409, code `market_unset`, message key `errors.market_unset`): buyer finder, storefront
  generate/regenerate/publish, outreach draft/approve/follow-up/reply draft, quote create/approve, ad generate, compliance.
- UI copy: "Hedef pazarınızı seçin" / "Choose your target market". Every new string in `tr.json` and `en.json`.
- App UI language (tr primary, en toggle) never changes with the market. Target-market text falls back to English.
- No invented compliance rules. No database rewrite of storefront documents.
- Cleanup scripts: dry run by default, `--yes` to delete, counts printed before and after, idempotent.
- Tests: `.venv/Scripts/python -m pytest -q -p no:cacheprovider` from `backend/`; frontend `npx tsc -b` and
  `node node_modules/oxlint/bin/oxlint <files>`. No attribution lines in commits. Do not push without asking.

## Review Focus

1. A company created before the deploy, with an old German storefront and no market after the cleanup: the public
   storefront still renders and accepts an RFQ; replying returns `market_unset`.
2. The weekly search cron with companies that have no market: they are skipped and not charged, others still run.
3. A lead whose country language has no PDF strings (e.g. JP): quote PDF and trade documents render in English.
4. Switching the market from FR to US: the next generated storefront has only English; the published FR page is unchanged.
5. `delete_demo.py --yes` on a database where a demo company's owner is also an admin: the company goes, the admin user stays.

---

### Task 1: One list of company data; account deletion uses it

**Files:**
- Create: `backend/app/services/company_data.py`
- Modify: `backend/app/routers/account.py` (use `wipe_company` and `wipe_user`)
- Test: `backend/tests/test_company_data.py`

**Interfaces:**
- Produces: `COMPANY_COLLECTIONS: tuple[str, ...]`, `NOT_COMPANY: frozenset[str]`,
  `async def company_counts(db, company: dict) -> dict[str, int]`,
  `async def wipe_company(db, company: dict) -> dict[str, int]`,
  `async def wipe_user(db, user: dict) -> int` (upload files + rows + the user; never an admin).

- [ ] Step 1: tests `test_every_collection_the_code_uses_is_classified`, `test_wipe_company_removes_only_that_company`,
  `test_wipe_company_also_removes_saved_searches_pulses_and_stats` (today's account deletion leaves these behind),
  `test_wipe_user_refuses_an_admin`.
- [ ] Step 2: run, expect import failure.
- [ ] Step 3: implement; `account.delete_account` calls `wipe_company` then `wipe_user`. `EXPORT` stays in account.py.
- [ ] Step 4: run with `tests/test_account.py`; expect pass.
- [ ] Step 5: commit `fix(account): delete every company collection, from one list`.

### Task 2: The two cleanup scripts

**Files:**
- Create: `backend/app/seed/clear_markets.py`, `backend/app/seed/delete_demo.py`
- Test: `backend/tests/test_cleanup_scripts.py`

**Interfaces:**
- Consumes: Task 1 `company_counts`, `wipe_company`, `wipe_user`.
- Produces: `async def clear_markets(db, *, yes: bool) -> dict`, `async def delete_demo(db, *, yes: bool, expect: int | None) -> dict`;
  CLI `python -m app.seed.clear_markets [--yes]`, `python -m app.seed.delete_demo [--yes --expect N]`.

- [ ] Step 1: tests: dry runs change nothing; `--yes` deletes only `is_demo_company: true` companies, their non-admin owners
  and stray `is_demo` leads (with their messages and quotes); `--yes` without a matching `--expect` aborts; a second run
  finds nothing; `clear_markets --yes` empties `markets` and leaves storefronts.
- [ ] Step 2: run, expect failure. Step 3: implement. Step 4: run, expect pass.
- [ ] Step 5: commit `feat(seed): one-time scripts to clear markets and delete demo companies`.

### Task 3: `core/markets.py`

**Files:** Create `backend/app/core/markets.py`; modify `frontend/src/data/countries.ts` (sort, drop the DE comment);
test `backend/tests/test_markets.py`.

**Interfaces:** Produces `MARKETS: dict[str, str]` (42 codes → language), `market_language(code: str | None) -> str`
("en" when unknown), `CountryCode` (Annotated `str`, upper-cased, must be in `MARKETS`),
`async def company_market(db, cid: str) -> str | None`, `async def require_market(db, cid: str) -> str` (409 `market_unset`).

- [ ] Tests: `MARKETS` keys equal `EXPORT_COUNTRIES` parsed from `countries.ts`; `market_language("FR") == "fr"`,
  `("US") == "en"`, `("XX") == "en"`, `(None) == "en"`; `company_market` is `None` with no row;
  `require_market` raises 409 `market_unset`. Implement; commit `feat(markets): market list, language and gate`.

### Task 4: Setting the market; no `"DE"` on read

**Files:** `models/product.py` (`MarketIn.country_code: CountryCode | None`), `routers/company.py` (onboarding inserts a
row only with a code; languages `[market_language(cc), "en"]` de-duplicated; new `PUT /api/market` with `null` = clear),
`routers/dashboard.py:32`, `routers/business.py:74`, `services/scoring.py:67`, `routers/leads.py:104`; tests in
`tests/test_markets.py`.

- [ ] Tests: onboarding with `market: null` → no row; with `"FR"` → row `languages ["fr","en"]`; with `"US"` → `["en"]`;
  `PUT /api/market` sets, changes and clears; another user cannot change it; dashboard `country_code` is `null` when
  unset; scoring gives 0 country points when unset. Commit `feat(markets): pick, change and clear the market`.

### Task 5: Gates on every market-dependent feature

**Files:** `routers/leads.py` (discover, find more, draft), `services/saved_search_service.py` (skip, no charge),
`routers/storefronts.py`, `routers/messages.py`, `services/followup_service.py` (skip), `routers/quotes.py`,
`routers/ads.py`, `routers/compliance.py:76`; test `tests/test_market_gate.py`.

- [ ] One parametrized test calls each blocked endpoint for a company without a market and expects 409 `market_unset`;
  the weekly search skips it and its credits are unchanged; a public RFQ to its storefront still returns 201.
  Commit `feat(markets): block market-dependent features until a market is set`.

### Task 6: Storefront in the market language

**Files:** `models/storefront.py`, `services/storefront_service.py` (lines 52, 63, 145, 159, 187, 294, 306, 312),
`routers/storefronts.py:25`, `routers/public.py:99,111,115`, prompts `sf_content.md`, `sf_market_adaptation.md`,
`sf_product_analysis.md`, `sf_regen_section.md`; frontend `storefront/types.ts`, `StorefrontView`,
`pages/storefront/Editor.tsx`; tests in `tests/test_storefront*.py`.

**Interfaces:** `SiteConfig.local: LocalizedContent | None`, `SiteConfig.local_lang: str | None`, legacy `de` accepted
by a `model_validator(mode="before")`; `MarketAdaptation.key_messages_local` (legacy `key_messages_de` accepted).

- [ ] Tests: legacy `{"de": ...}` loads as `local`/`"de"` and dumps as `local`; FR company → `local_lang "fr"`, AI-down
  fallback English; US company → `local is None`; storefront looked up by company only; editor tabs show language names.
  Commit `feat(storefront): content in the target market's language plus English`.

### Task 7: English fallback for target-market text

**Files:** `services/outreach_service.py:96,123`, `routers/quotes.py:132`, `services/pdf_service.py:187`,
`services/ad_service.py:18,66`, `services/followup_service.py:72`.

- [ ] Tests: `buyer_language` is gone in favour of `market_language`; a JP lead's quote PDF and each trade document render
  with English strings and no KeyError; ad fallback copy and CTA for "fr" are English. Commit
  `fix(outreach): fall back to English when a language has no ready-made text`.

### Task 8: Frontend market picking and the gate

**Files:** `pages/onboarding/StepMarket.tsx`, `Wizard.tsx:69`, Firm page under `pages/company`, new
`components/MarketGate.tsx`, `pages/leads/LeadFinder.tsx:37`, the storefront, outreach, quote, ad and compliance pages
that start a blocked action, `api/` error mapping, `i18n/tr.json` + `en.json`.

- [ ] StepMarket lists all `EXPORT_COUNTRIES` via `countryName()`, nothing preselected, plus "Sonra seçeceğim"; Wizard
  sends the code or `null`; Firm page select calls `PUT /api/market`; `MarketGate` shows the copy and the select inline
  and hides the action; `market_unset` from the API shows the same copy; texts per spec "UI text". `tsc` and `oxlint`
  clean. Commit `feat(ui): choose the target market; block features until it is set`.

### Task 9: One place for UI languages

**Files:** create `frontend/src/i18n/languages.ts` (`UI_LANGUAGES = ['tr', 'en'] as const`); `i18n/index.ts`
(`detect()`), `LanguageSwitch` users; backend `models/auth.py:46` from one constant.

- [ ] A check that no other frontend file hard-codes `'tr' | 'en'` as the UI language list; switching the UI to English
  leaves storefront/outreach languages unchanged (backend test). Commit `refactor(i18n): one list of UI languages`.

### Task 10: Delete the demo code

**Files:** per spec "Delete the demo companies" (backend routers/services/seed/settings, frontend pages/components,
demo tests and i18n keys).

- [ ] Grep test: no `is_demo`, `demo_service`, `list_demo_companies`, `DemoGuide`, `DemoBadge` left in `app/` or
  `frontend/src`; full backend suite, `tsc` and `oxlint` pass. Commit `chore: remove the demo companies`.

### Task 11: Final guards

- [ ] Grep test: no `"DE"` default left in `routers/` or `services/`; full suite; manual run of both scripts in dry-run
  mode against a mongomock database. Hand over the run order: deploy, then `delete_demo` (dry run, then `--yes --expect N`),
  then `clear_markets` (dry run, then `--yes`).
