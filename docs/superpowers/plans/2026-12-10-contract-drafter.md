# Contract Drafter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** From an approved quote or a buyer, the producer gets an export sales contract or a mutual NDA as a bilingual PDF whose fields come from the
app's records and pass a visible check list; legal text comes only from fixed, versioned templates.

**Architecture:** Templates live in `backend/app/seed/contract_templates.json` (clause text with `{field}` placeholders, TR/EN/DE). `contract_service`
fills fields from records, optionally maps the producer's notes to fixed choices with the LLM (checked), and runs a deterministic checker. The PDF is
built only when every check passes. An admin marks a template version as lawyer-reviewed; until then every PDF says so.
The user-facing name is "Sözleşmeler" (Contracts); the code uses `contracts` to avoid confusion with the existing `verifications` documents.

**Tech Stack:** FastAPI, Pydantic, ReportLab (`pdf_service` fonts and styles), `llm_service`, React, Playwright, pypdf (tests).

**Spec:** `docs/superpowers/specs/2026-12-10-business-agents-design.md` (Agent 3)

## Global Constraints

- Commands, errors, i18n parity, prompt rules, commit rules: as in `docs/superpowers/plans/2026-12-10-ads-studio.md`.
- Clause text never comes from the LLM, never from the producer's notes. The LLM output is limited to the fields of `TermsOut`.
- Draft header, exact: TR "TASLAK — imzalamadan önce kontrol edin", EN "DRAFT — check before signing", DE "ENTWURF — vor der Unterschrift prüfen".
- Unreviewed-template line, exact: TR "Şablon henüz hukukçu tarafından onaylanmadı.", EN "This template has not yet been reviewed by a lawyer.",
  DE "Diese Vorlage wurde noch nicht anwaltlich geprüft."
- Sales contracts only from quotes with `status == "sent"` (else 409 `quote_not_approved`, existing key); NDA from any lead not `do_not_contact`.
- `price_floor` never appears; the price is the quote's `unit_price`.

## Review Focus

- Quote total 1.234 units × 3,333 EUR: `total` is computed with `round(q * p, 2)` and the check compares to the cent — no float drift (`7.1 * 3` style).
- Producer notes say "teslim 6 hafta" but the LLM returns 8: delivery_weeks dropped (number not in notes), field stays empty → `required_missing` blocks the PDF with a plain message.
- Quote valid until yesterday: `quote_expired` blocks; message tells the producer to make a new quote.
- Buyer country FR: PDF is Turkish + English (not German); `de` only for DE/AT/CH via `outreach_service.buyer_language`.
- Editing a contract marked final: 409 `contract_final`, the PDF does not change.

---

### Task 1: Templates and lawyer-review status

**Files:**
- Create: `backend/app/seed/contract_templates.json`, `backend/app/services/contract_service.py`, `backend/app/routers/admin_contracts.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_contract_templates.py`

**Interfaces:**
- Template file shape: `[{"kind": "sales_contract"|"nda", "version": 1, "title": {"tr","en","de"}, "fields": [names], "clauses": [{"id", "title": {...}, "text": {...}}]}]`.
  - `sales_contract` fields: `contract_date, seller_name, seller_city, buyer_name, buyer_country, product_name, hs_code, quantity, unit, unit_price, currency, total,
    incoterm, incoterm_place, payment_terms, delivery_weeks, governing_law, forum`. Clauses: parties, goods, price_and_total, delivery (Incoterms® 2020),
    payment, packaging_and_marking, inspection_and_claims (written notice within 14 days of arrival), force_majeure, governing_law, disputes, entire_agreement, signatures.
  - `nda` fields: `contract_date, seller_name, seller_city, buyer_name, buyer_country, purpose, term_years, governing_law, forum`. Clauses: parties, purpose,
    confidential_information, obligations, exclusions, term, return_of_information, governing_law, disputes, signatures.
  - Choice texts in the same file under `"choices"`: `payment_terms` (cash_advance, advance_30_70, lc, cad), `governing_law` (tr, cisg_tr), `forum` (istac, icc, courts_tr), each `{"tr","en","de"}`.
  - The implementer writes plain, conventional clause text in all three languages and adds `"draft_note": "written by the developer, not reviewed by a lawyer"` to each template.
- Produces: `load_templates() -> dict[str, dict]` (cached, keyed by kind; latest version), `async review_status(db, kind: str, version: int) -> dict | None`
  (`contract_template_reviews` doc `{_id: "<kind>:<version>", reviewed_by, reviewed_at, note}`).
  Admin API (`require_admin`): `GET /api/admin/contract-templates` → `[{kind, version, reviewed: bool, reviewed_at, note}]`;
  `PUT /api/admin/contract-templates/{kind}/{version}/review` `{note: str 1..300}` → marks reviewed; `DELETE` same path → unmarks.

- [ ] **Step 1: Write the failing tests**: `test_every_clause_has_three_languages_and_known_placeholders` (every `{x}` in every text is in the template's `fields` or is a choice placeholder `{payment_terms_text}` / `{governing_law_text}` / `{forum_text}`);
  `test_admin_marks_template_reviewed` (producer → 403, admin → reviewed true, DELETE → false); `test_unknown_kind_404`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** the JSON, loader, review status and admin router.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(contracts): versioned contract templates with lawyer-review status`

### Task 2: Fill, read notes, check

**Files:**
- Create: `backend/app/models/contract.py`, `backend/app/prompts/contract_terms.md`
- Modify: `backend/app/services/contract_service.py`
- Test: `backend/tests/test_contract_service.py`

**Interfaces:**
- Produces:
  - `fields_from_records(kind: str, company: dict, lead: dict, quote: dict | None, product: dict | None, today: date) -> dict` — `total = round(quantity * unit_price, 2)`,
    `hs_code` from the product's confirmed code or `""`, `governing_law="cisg_tr"`, `forum="istac"`, `term_years=2` (nda), `contract_date=today.isoformat()`.
  - `class TermsOut(BaseModel)`: `payment_terms: Literal[...] | None`, `incoterm: Literal["EXW","FCA","FOB","CIF","DAP"] | None`, `incoterm_place: str | None (≤ 80)`,
    `delivery_weeks: int | None`, `governing_law: Literal["tr","cisg_tr"] | None`, `forum: Literal["istac","icc","courts_tr"] | None`, `term_years: int | None`, `purpose: str | None (≤ 200)`.
  - `clean_terms(out: TermsOut, notes: str) -> dict` — keeps only non-None values; drops `delivery_weeks`/`term_years` unless that number appears in `notes`;
    drops `incoterm_place` unless it appears in `notes` (Turkish-aware fold, `core.text.tr_fold`); drops `purpose` if it has digits.
  - `check(kind: str, fields: dict, company: dict, lead: dict, quote: dict | None, today: date) -> list[dict]` — each `{"code", "ok": bool, "field": str|None}`; codes:
    `required` (one per empty required field; `hs_code` and `incoterm_place` required for sales_contract), `total_matches` (`round(quantity*unit_price, 2) == total`),
    `quote_valid` (`valid_until >= today`), `incoterm_known`, `payment_terms_known`, `seller_matches` (`seller_name == company["name"]`), `buyer_matches`
    (`buyer_name == lead["company_name"]`), `delivery_range` (1–52), `term_range` (1–10, nda).
  - `passed(checks) -> bool`.

- [ ] **Step 1: Write the failing tests**: `test_fields_from_quote_total_to_the_cent` (1234 × 3.333 → 4112.92); `test_clean_terms_drops_numbers_not_in_notes`;
  `test_clean_terms_keeps_place_in_notes` ("FOB Mersin" in notes → `incoterm_place == "Mersin"`); `test_check_flags_each_failure` (parametrized: empty hs_code, total off by 0.01,
  expired quote, buyer renamed, delivery 60); `test_all_pass_for_clean_quote`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** the model, the prompt (role: export contract assistant; read the producer's notes and pick values only from the allowed lists; numbers only
  if written in the notes; never write clause text; JSON schema of `TermsOut`; "Do not invent facts…"), and the functions.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(contracts): fill from records, read notes, check`

### Task 3: Contract PDF

**Files:**
- Modify: `backend/app/services/pdf_service.py`, `backend/app/pdf_strings.json` (file names and labels only)
- Test: `backend/tests/test_contract_pdf.py`

**Interfaces:**
- Produces: `contract_pdf(template: dict, fields: dict, langs: tuple[str, str], final: bool, reviewed: bool) -> bytes` — `langs = ("tr", buyer_language)`, with `"en"` when
  the buyer language has no template text. Each clause: title, Turkish text, then the buyer-language text (smaller, grey). Placeholders filled with escaped field values;
  choice placeholders from `choices`; numbers and dates formatted per language. Header: draft line (Global Constraints) unless `final`; the unreviewed line on every page unless `reviewed`.
  Last clause renders two signature blocks (name, title, date, signature) — empty lines, no images.

- [ ] **Step 1: Write the failing tests** (read text with `pypdf`): `test_draft_header_and_unreviewed_note`; `test_final_reviewed_has_neither`;
  `test_de_buyer_gets_german_text`; `test_fields_escaped` (`buyer_name="A & <B>"` renders literally).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** reusing `register_fonts`, `_style`, `_p` from `pdf_service`.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(contracts): bilingual contract PDF with draft and review marks`

### Task 4: Contracts API, credits and data lifecycle

**Files:**
- Create: `backend/app/routers/contracts.py`; Modify: `backend/app/main.py`, `backend/app/services/billing_service.py` (`DEFAULT_PRICES["document_draft"] = 2`),
  `backend/app/routers/account.py` (`contracts` in `EXPORT`), `backend/app/services/demo_service.py` (`contracts` in `ACTIVITY`), `backend/tests/test_ownership.py`
- Test: `backend/tests/test_contracts.py`

**Interfaces:**
- Produces (company-scoped, `/api/contracts`):
  - `POST /api/contracts` `{kind, lead_id, quote_id?: str, notes?: str ≤ 2000}` → `{"job_id"}`; steps `["fields", "terms", "checks"]`; `terms` is skipped (`agent_steps.skip_step`) when
    notes are empty — no LLM, no charge; with notes `run_ai_step(..., action="document_draft")`, fallback = no changes. Result `{"contract": doc}`.
  - `GET /api/contracts?lead_id=` → list; `GET /api/contracts/{contract_id}` → doc with fresh `checks`.
  - `PATCH /api/contracts/{contract_id}` `{fields: dict}` (only keys in the template's fields) → re-checks and saves; 409 `contract_final` when final.
  - `POST /api/contracts/{contract_id}/final` → 409 `checks_failed` unless all pass; sets `status="final"`, `final_at`.
  - `GET /api/contracts/{contract_id}/pdf` → 409 `checks_failed` unless all pass; `application/pdf` attachment.
  - `DELETE /api/contracts/{contract_id}` → 204.
- Doc: `{company_id, lead_id, quote_id, kind, template_version, fields, langs, status: "draft"|"final", source: "records"|"llm", created_at, final_at}`.
- New error keys: `checks_failed`, `contract_final` (TR: "Belgedeki kontroller geçmedi. Kırmızı satırları düzeltin.", "Son hali verilmiş belge değiştirilemez. Yeni bir taslak hazırlayın.").

- [ ] **Step 1: Write the failing tests**: `test_nda_without_notes_is_free_and_ready`; `test_sales_contract_needs_sent_quote_409`; `test_notes_charge_two_and_fill_terms`;
  `test_pdf_blocked_until_checks_pass` (empty hs_code → 409, PATCH hs_code → 200 PDF); `test_final_locks_edits`; `test_other_company_contract_404`; `test_delete_account_removes_contracts`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** the router, register, price, collection lists and SWEEP entries for the 5 `{contract_id}` routes.
- [ ] **Step 4: Run** the full backend suite — Expected: all pass.
- [ ] **Step 5: Commit** `feat(contracts): contracts API with checks, credits and data lifecycle`

### Task 5: Contract screens

**Files:**
- Create: `frontend/src/pages/contracts/ContractEditor.tsx`, `frontend/src/pages/admin/ContractTemplates.tsx`
- Modify: `frontend/src/pages/leads/LeadDetail.tsx` (a "Sözleşmeler" card), `frontend/src/App.tsx` (routes `/contracts/:id`, `/admin/contract-templates`),
  `frontend/src/components/frame/menu.ts` (`ADMIN_LINKS` entry), `tr.json`/`en.json` (`contracts.*`, `nav.contractTemplates`, `billing.actions.document_draft`, new error keys)
- Test: `frontend/e2e/contracts.spec.ts`

**Interfaces:**
- Lead card: list of the lead's contracts (kind, status, date) and two buttons: "Gizlilik sözleşmesi hazırla" and "Satış sözleşmesi hazırla" (the second lets the producer
  pick one of the lead's sent quotes; disabled with a hint when there is none). Both open a small form with an optional notes box
  ("Özel şartlarınızı yazın, biz uygun alanlara yerleştirelim — ör. %30 peşin, 6 haftada teslim, FOB Mersin").
- Editor: the fields as inputs (choices as selects), the check list (✓ green / ✗ red with a plain sentence per code and field), "Kaydet", "PDF indir (taslak)"
  (disabled while any check fails), "Son hali olarak işaretle" (confirm dialog: "Son hali verilen belge bir daha değiştirilemez."), the unreviewed-template
  notice when applicable, and a fixed line: "KOBİ-GPT sözleşme metnini sabit şablondan alır; yapay zekâ yalnızca notlarınızı alanlara yerleştirir. İmzalamadan önce bir hukukçuya gösterin."
- Admin page: table of templates with reviewed status, a note field and "Hukukçu onayladı" / "Onayı kaldır".

- [ ] **Step 1: Write the failing e2e**: on a demo lead, prepare an NDA (mock API), see a failing check, fix the field, see all green, download link enabled;
  admin marks a template reviewed (mock) and the PUT body carries the note.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** the screens and strings.
- [ ] **Step 4: Run** the e2e file, `npm run build`, `npx oxlint`, full e2e and `tests/test_i18n.py` — Expected: all pass.
- [ ] **Step 5: Commit** `feat(contracts): contract editor, lead card and template review page`
