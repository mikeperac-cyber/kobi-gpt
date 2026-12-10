# Finance Advisor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A weekly, on-demand finance review on the cash page: computed findings with exact numbers, each explained in plain language with a next step.

**Architecture:** A pure `finance_service.findings()` reads the existing cash forecast, money items, recurring costs, TCMB rates and product ledger and
returns coded findings with numbers. The AI only rewrites each finding as advice and may use only that finding's numbers (checked); template
sentences are the fallback. Reviews are stored in `finance_reviews`, like `business_pulses`.

**Tech Stack:** FastAPI, Pydantic, existing `cash_service`, `fx_service`, `business_service`, `llm_service`; React, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-10-business-agents-design.md` (Agent 2)

## Global Constraints

- Commands: as in `docs/superpowers/plans/2026-12-10-ads-studio.md`.
- Business finance only. Never name a currency, fund, stock, crypto or bank product to buy; never give tax rates. The prompt says so and
  `check_advice` drops any sentence containing these words (TR/EN): "yatırım", "hisse", "fon", "kripto", "borsa", "invest", "stock", "fund", "crypto".
- Fixed footer, exact text — TR: "Bu bir yatırım tavsiyesi değildir. Vergi, kredi ve finansman kararları için mali müşavirinize danışın."
  EN: "This is not investment advice. For tax, credit and financing decisions, talk to your accountant."
- Amounts shown to the producer are the computed numbers, labelled "tahmini" where they use TCMB rates.
- Errors, i18n parity, prompt rules, commit rules: as in the ads plan.

## Review Focus

- A company with no cash data at all: `findings` returns `[]`, the card says "Önce nakit planına alacak ve borç ekleyin", no AI call, no credit.
- No TCMB rates (fetch failed): TRY-based findings (`pay_soon_gap`, `fx_mismatch`, `concentration`) are skipped, others still appear.
- Only one buyer: no `concentration` finding (needs ≥ 2 counterparties).
- Advice text that rounds 12.345,67 to "12 bin": dropped by the number check → template sentence for that finding.
- Two clicks in a row: rate-limited like the pulse (`_pulse_limiter` pattern), second click doesn't charge twice.

---

### Task 1: Compute the findings

**Files:**
- Create: `backend/app/services/finance_service.py`
- Test: `backend/tests/test_finance_service.py`

**Interfaces:**
- Consumes: `cash_service.forecast, remaining, item_status, to_try`, `business_service.ledger_row, LOW_MARGIN_PCT`.
- Produces: `findings(items: list[dict], costs: list[dict], snapshot: dict | None, products: list[dict], today: date, rates: dict | None) -> list[dict]`;
  each finding `{"code": str, "severity": "high"|"medium"|"info", "numbers": dict[str, float|int|str], "link": str}`; max 6, sorted high → info, then by code.
- Codes, triggers and numbers (spec):
  - `short_cash` (high, `/cash`): forecast `short_cash` → `{"month": "YYYY-MM", "amount_try": float|None}`.
  - `overdue` (high, `/cash`): overdue receivables > 0 → `{"count": int, "amount_try": float|None}` plus per-currency totals as `amount_EUR` etc.
  - `pay_soon_gap` (medium, `/cash`): rates present and TRY(payables + recurring due ≤ 14 days) > TRY(receivables due ≤ 14 days) → `{"out_try", "in_try", "gap_try"}`.
  - `fx_mismatch` (medium, `/cash`): rates present, ≥ 60 % of open receivables (TRY value) in EUR/USD and ≥ 60 % of the next 3 forecast months' `out` (TRY value) in TRY → `{"foreign_share_pct": int, "try_cost_share_pct": int}`.
  - `concentration` (medium, `/leads`): rates present, ≥ 2 counterparties, top one ≥ 50 % of open receivables (TRY) → `{"counterparty": str, "share_pct": int}`.
  - `low_margin` (medium, `/products`) / `missing_cost` (info, `/products`): counts from `ledger_row` → `{"count": int}`.
  - `stale_snapshot` (info, `/cash`): forecast `snapshot_stale` → `{}`.
  Money rounded to 2 decimals, percentages to whole numbers.

- [ ] **Step 1: Write the failing tests** — one per code with the smallest data that triggers it and one that just misses it (e.g. 59 % vs 60 %, one counterparty),
  plus `test_no_data_no_findings`, `test_no_rates_skips_try_findings`, `test_max_six_sorted_by_severity`. Use `today = date(2026, 12, 10)` and rates `{"EUR": {"buy": 40.0, "sell": 40.2}, "USD": {"buy": 35.0, "sell": 35.2}}` (match the shape `cash_service.to_try` reads; check `tests/test_cash_service.py` for an existing rates fixture and reuse it).
- [ ] **Step 2: Run** `.venv/Scripts/python.exe -m pytest -q tests/test_finance_service.py` — Expected: FAIL.
- [ ] **Step 3: Implement** `findings` by calling `forecast(...)` once and deriving everything else from its output and the items.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(finance): compute cash and margin findings`

### Task 2: Advice step, API and credits

**Files:**
- Create: `backend/app/models/finance.py`, `backend/app/prompts/finance_advice.md`, `backend/app/routers/finance.py`
- Modify: `backend/app/services/finance_service.py`, `backend/app/main.py`, `backend/app/services/billing_service.py` (`DEFAULT_PRICES["finance_review"] = 3`),
  `backend/app/routers/account.py` (`finance_reviews` in `EXPORT`), `backend/app/services/demo_service.py` (`finance_reviews` in `ACTIVITY`)
- Test: `backend/tests/test_finance_advice.py`

**Interfaces:**
- Produces:
  - `class AdviceItem(BaseModel)`: `code: str`, `text: str (max 300)`; `class AdviceOut(BaseModel)`: `items: list[AdviceItem] (max 6)`, `ask_accountant: list[str] (max 3, each ≤ 200)`.
  - `check_advice(out: AdviceOut, found: list[dict]) -> AdviceOut` — keeps an item only if its code is a finding code, every number in its text appears in
    that finding's numbers (compare digits after removing thousands separators "." and "," the way the ads/pulse checks do; also allow the
    `month` string), and it contains none of the banned words; drops any `ask_accountant` line with digits or banned words.
  - `fallback_advice(found: list[dict], lang: str) -> AdviceOut` — one fixed TR/EN sentence per code with its numbers formatted.
  - `GET /api/finance/advice` → `{"review": doc|None, "stale": bool (older than 7 days or none)}`.
  - `POST /api/finance/advice` → `{"job_id"}`; steps `["findings", "advice"]`; zero findings → finishes with `{"review": None, "empty": true}` and no charge; otherwise
    `run_ai_step(..., action="finance_review")`; missing items filled from `fallback_advice`; doc `{company_id, findings, advice, source, ui_language, created_at}` in `finance_reviews`.
  - Rate limit: reuse the limiter class used by `/api/business/pulse`.

- [ ] **Step 1: Write the failing tests**: `test_check_advice_drops_invented_numbers`, `test_check_advice_drops_investment_words`, `test_advice_job_charges_three`,
  `test_llm_failure_gives_template_free`, `test_no_findings_no_charge_no_llm`, `test_partial_llm_answer_filled_from_template` (LLM covers 1 of 2 findings → both shown).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** the models, prompt (role: calm finance coach for a small Turkish manufacturer; explain each finding in ui_language in ≤ 2 sentences with one concrete next step; only the finding's numbers; no investment, tax-rate or loan-product advice; up to 3 questions to ask the accountant; JSON schema of `AdviceOut`), check, fallback and router; register in `main.py`.
- [ ] **Step 4: Run** the full backend suite — Expected: all pass.
- [ ] **Step 5: Commit** `feat(finance): finance advisor API with checked advice`

### Task 3: Finance advisor card on the cash page

**Files:**
- Create: `frontend/src/pages/cash/FinanceAdvisor.tsx`; Modify: `frontend/src/pages/cash/CashPage.tsx` (card at the top), `tr.json`/`en.json`
  (`finance.*`, `billing.actions.finance_review`)
- Test: `frontend/e2e/finance-advisor.spec.ts`

**Interfaces:**
- Consumes: Task 2 routes; `useJob`, `AgentSteps`, `Card`, `Button`, `Badge`, `formatMoney`, `formatNumber`.
- Card: title `"Finans Danışmanı"` / `"Finance advisor"`; button `"Durumumu incele"` / `"Review my situation"`; each finding shows a severity badge
  (Acil / Dikkat / Bilgi), the advice text, the computed numbers underneath ("tahmini" when TRY-converted) and a link button to `link`;
  then "Muhasebecinize sorun" with the questions; then the fixed footer (Global Constraints). Empty state: "Önce nakit planına alacak ve borç ekleyin."

- [ ] **Step 1: Write the failing e2e**: mock `GET/POST /api/finance/advice` and the job with two findings (`short_cash`, `overdue`); assert both texts, the
  "Acil" badges, the footer text exactly, and that clicking the `overdue` link stays on `/cash`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** the card and strings.
- [ ] **Step 4: Run** the e2e file, `npm run build`, `npx oxlint`, full e2e and `tests/test_i18n.py` — Expected: all pass.
- [ ] **Step 5: Commit** `feat(finance): finance advisor card on the cash page`
