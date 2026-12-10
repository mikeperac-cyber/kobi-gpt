# Buyer Finder Upgrade, Weekly Buyer Search and WhatsApp Sending — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The buyer finder returns phones, fit scores and "more" results; on paid plans it searches again every Monday by itself; approved messages to buyers who wrote can go out on WhatsApp.

**Architecture:** Finder changes stay in `lead_search_service` / `lead_discovery_service` and their prompts. Weekly search is a new `saved_search_service` + two routers (`saved_searches`, `internal`), started by a GitHub Actions cron that calls the internal route once per due search. WhatsApp is a channel option on the existing single approval path (`outreach_service.approve_and_send`); the browser opens `wa.me`.

**Tech Stack:** FastAPI, pgstore/mongomock, pytest (asyncio), React + Vite + Tailwind, react-i18next, Playwright e2e, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-10-buyer-finder-whatsapp-design.md`

## Global Constraints

- Human-in-the-loop: nothing reaches a buyer without approval; weekly runs only find companies, never contact them.
- Every AI call goes through `llm_service` and is logged in `agent_runs`; prompts live in `backend/app/prompts/*.md` with the "do not invent facts" rule.
- AI output never carries emails, URLs or phone numbers; phones come from page text by code only, and only when labelled.
- `lead_search` costs 5 credits, charged only on success via `agent_steps.run_ai_step(action="lead_search")`; a run with no company left to judge costs nothing.
- Paid plans = `billing.plan` in `("start", "pro", "house")`. Demo companies (`is_demo_company`) get no weekly search and no "find more".
- At most 3 saved searches with `active: True` per company (paused-by-plan ones count).
- WhatsApp only when the lead `source == "rfq"` or the lead has ≥1 inbound message. Quotes stay email-only.
- A WhatsApp approval is `status: "sent"`, `delivery_channel: "whatsapp"`, counts toward the daily limit, starts the follow-up clock.
- Fit score is shown as "tahmini" (estimated) and does not change the lead's existing `score`.
- Dashboard note and digest count verified buyers only; nothing shown or sent when the count is 0.
- Bilingual UI: every new string in both `frontend/src/i18n/tr.json` and `en.json` (Turkish first); storefront strings in `frontend/src/storefront/strings.ts` for every storefront language.
- Secrets: `CRON_SECRET` only in Render env and GitHub repo secrets; `render.yaml` lists it with `sync: false`; never in a committed file. Never print `.env` values.
- Commits: no attribution lines. Do not push.
- Every new `{id}` route is added to `SWEEP` in `backend/tests/test_ownership.py`.

## Review Focus

1. A contact page lists "Tel" and "Fax" on one line, or a VAT/registration number after "Tel."-like text — only the phone must be taken (Task 1 test `test_company_phones_skips_fax_and_ids`).
2. The cron call retried after a cut-off run in the same week must not run or charge the search twice (Task 7 test `test_stale_running_marked_error_not_rerun`).
3. A company downgraded to trial keeps saved searches, but the cron must skip them and the UI must show them paused (Task 6 test `test_downgrade_pauses_not_deletes`, Task 7 test `test_due_skips_unpaid_and_demo`).
4. Approving with `channel: "whatsapp"` for a cold lead (never wrote) must be refused and leave the draft a draft (Task 5 test `test_whatsapp_refused_for_cold_lead_stays_draft`).
5. "Find more" with another company's job id must 404, and with a job still running must 409 (Task 4 test `test_find_more_rejects_foreign_and_running_jobs`).

---

### Task 1: Company phones in finder results

**Files:**
- Modify: `backend/app/core/text.py` (new `normalize_phone`, used here and in Task 5)
- Modify: `backend/app/services/lead_search_service.py` (new `company_phones`)
- Modify: `backend/app/services/lead_discovery_service.py` (`rcall` fetch rule, `build_candidates` adds `phone`)
- Modify: `backend/app/routers/leads.py` (`accept_candidates` stores `phone`)
- Test: `backend/tests/test_lead_search.py`, `backend/tests/test_lead_discovery.py`, `backend/tests/test_lead_discovery_api.py`

**Interfaces:**
- Produces: `company_phones(text: str) -> list[str]` — normalised `"+" + digits`, order of appearance, no duplicates. Candidate dicts gain `"phone": str` ("" if none). Leads created by accept gain `phone`.

- [ ] **Step 1: Write the failing tests** in `test_lead_search.py`:

```python
def test_company_phones_needs_a_label():
    assert ls.company_phones("Tel.: +49 (0)40 123 456-0\nTelefax: +49 40 999 99") == ["+49401234560"]
    assert ls.company_phones("Call 040 123 4567 today") == []  # no label, no phone

def test_company_phones_labels_and_normalising():
    text = "Telefon: 0049 89 1234567\nWhatsApp +90 532 111 22 33\nPhone: +1 (212) 555-0100"
    assert ls.company_phones(text) == ["+49891234567", "+905321112233", "+12125550100"]

def test_company_phones_skips_fax_and_ids():
    assert ls.company_phones("Fax: +49 40 1234567  Tel: +49 40 7654321") == ["+49407654321"]
    assert ls.company_phones("Tel: 12345") == []           # under 8 digits
    assert ls.company_phones("USt-IdNr.: DE123456789") == []
```

Normalisation rule (shared with Task 5's `normalize_phone`, so put it in `backend/app/core/text.py` now and call it from here): a literal `(0)` is removed; a leading `00` becomes `+`; spaces, brackets, dots, slashes and dashes are dropped; the result is `+` + digits (a number with no country prefix keeps its leading `0`, e.g. `Tel: 040 1234567` → `+0401234567`). 8–15 digits accepted. Labels (case-insensitive, followed by optional `.`/`:`): `tel`, `phone`, `telefon`, `téléphone`, `teléfono`, `telefono`, `whatsapp`, `fon`; a match whose label is part of `fax`/`telefax` is skipped.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && python -m pytest tests/test_lead_search.py -q -k phones`
Expected: FAIL with `AttributeError: ... has no attribute 'company_phones'`

- [ ] **Step 3: Implement `company_phones`** with one compiled regex: label, optional punctuation/space, then the number run `\+?[\d\s()./-]{7,}\d` on the same line.

- [ ] **Step 4: Write the failing discovery tests** in `test_lead_discovery.py`:
  - `test_candidate_gets_labelled_phone`: `R("a.de", "Kontakt info@a.de Tel: +49 40 1234567")` with a verified judgement → candidate `phone == "+49401234567"`.
  - `test_contact_pages_fetched_when_email_but_no_phone`: result text has `info@a.de` but no phone; fake `extract` records URLs and returns `{"https://a.de/kontakt": "Telefon: +49 40 7654321"}` → `https://a.de/kontakt` was requested and candidate `phone == "+49407654321"`.
  - `test_no_fetch_when_email_and_phone_present`: text has both → `extract` not called (record calls; assert empty).
  And in `test_lead_discovery_api.py`: `test_accept_stores_phone` — `_cand(0, "nuss.de", phone="+49401234567")`, accept index 0 → `GET /api/leads/{id}` has `phone == "+49401234567"`.

- [ ] **Step 5: Run to verify they fail**

Run: `cd backend && python -m pytest tests/test_lead_discovery.py tests/test_lead_discovery_api.py -q -k "phone or fetched or no_fetch"`
Expected: FAIL (KeyError `phone` / extract not called)

- [ ] **Step 6: Implement.** In `rcall`, `need` = results missing a role email **or** missing a phone. In `build_candidates`, `"phone": next(iter(ls.company_phones(r["text"])), "")`. In `accept_candidates`, pass `"phone": c.get("phone") or ""` into `_make`.

- [ ] **Step 7: Run the three test files**

Run: `cd backend && python -m pytest tests/test_lead_search.py tests/test_lead_discovery.py tests/test_lead_discovery_api.py -q`
Expected: all pass

- [ ] **Step 8: Commit**

```bash
git add backend/app/core/text.py backend/app/services/lead_search_service.py backend/app/services/lead_discovery_service.py backend/app/routers/leads.py backend/tests/test_lead_search.py backend/tests/test_lead_discovery.py backend/tests/test_lead_discovery_api.py
git commit -m "feat(finder): company phone numbers from contact pages"
```

---

### Task 2: Fit score, more page text, better ordering

**Files:**
- Modify: `backend/app/models/lead.py` (`Judged.fit`)
- Modify: `backend/app/prompts/lead_qualify.md`
- Modify: `backend/app/services/lead_discovery_service.py` (`jcall` text cap, `build_candidates`)
- Modify: `backend/app/routers/leads.py` (accept stores `fit`)
- Test: `backend/tests/test_lead_discovery.py`, `backend/tests/test_lead_discovery_api.py`

**Interfaces:**
- Produces: `Judged.fit: int = Field(default=3, ge=1, le=5)`. Candidates gain `"fit": int | None` (None when unverified). Sort key: `(verified, fit or 0, has email, has phone)` descending, stable. Leads gain `fit` (not used by `score_for_company`).

- [ ] **Step 1: Write the failing tests** in `test_lead_discovery.py`:
  - `test_fit_orders_verified_candidates`: three verified results with fits 2, 5, 4 → candidate order fits `[5, 4, 2]`.
  - `test_unverified_has_no_fit`: an unverified result → `fit is None`.
  - `test_judge_sees_6000_chars`: a result with 8,000 chars of text; capture the `pages` context passed to the fake LLM for `lead_qualify` (inspect `fake_llm` prompt) → the page text in the prompt is 6,000 chars long (assert the 6,000th char marker present and the 6,001st absent).
  - `test_fit_out_of_range_rejected`: `Judged(**{..., "fit": 6})` raises `ValidationError`.
  In `test_lead_discovery_api.py`: `test_accept_stores_fit_without_changing_score` — accept a candidate with `fit=5` and one identical with `fit=1` (different domains) → both leads have their `fit` and equal `score`.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && python -m pytest tests/test_lead_discovery.py tests/test_lead_discovery_api.py -q -k "fit or 6000"`
Expected: FAIL

- [ ] **Step 3: Implement.** Add `fit` to `Judged`; in the prompt add the field to the schema (`"fit": 1`) and the rule: "fit: 5 = the page clearly says they import or sell this exact kind of product; 3 = related products; 1 = barely related. Judge only from the page text." In `jcall` cap each page's text at 6000 (was 3000). `build_candidates` sets `fit` and sorts as above. Accept passes `"fit": c.get("fit")`.

- [ ] **Step 4: Run tests**

Run: `cd backend && python -m pytest tests/test_lead_discovery.py tests/test_lead_discovery_api.py tests/test_scoring.py -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/lead.py backend/app/prompts/lead_qualify.md backend/app/services/lead_discovery_service.py backend/app/routers/leads.py backend/tests/test_lead_discovery.py backend/tests/test_lead_discovery_api.py
git commit -m "feat(finder): fit score from 1 to 5 and a fuller read of each page"
```

---

### Task 3: Cheaper model for simple steps

**Files:**
- Modify: `backend/app/core/config.py` (`llm_model_light: str = ""`)
- Modify: `backend/app/services/llm_service.py` (`_model`, `_get_provider(light)`, `generate_json(..., light=False)`)
- Modify: `backend/app/services/lead_discovery_service.py` (`qcall`, `jcall` pass `light=True`)
- Modify: `.env.example` (`LLM_MODEL_LIGHT=` with a one-line comment), `render.yaml` (`LLM_MODEL_LIGHT`, `sync: false`)
- Test: `backend/tests/test_llm_service.py`

**Interfaces:**
- Produces: `_model(light: bool) -> str` = `(s.llm_model_light if light else "") or s.llm_model`. `generate_json(name, context, schema, *, run_type, company_id, images=(), timeout=None, light: bool = False)`. A test-injected `_provider` is still returned as-is.

- [ ] **Step 1: Write the failing tests**

```python
def test_light_model_falls_back_to_main(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "big"); monkeypatch.setenv("LLM_MODEL_LIGHT", "")
    get_settings.cache_clear()
    assert llm_service._model(True) == "big" and llm_service._model(False) == "big"

def test_light_model_used_only_when_asked(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "big"); monkeypatch.setenv("LLM_MODEL_LIGHT", "small")
    get_settings.cache_clear()
    assert llm_service._model(True) == "small" and llm_service._model(False) == "big"
```

Plus `test_generate_json_light_builds_light_provider`: with `_provider` unset, a fake provider class registered in `_PROVIDERS` for the configured provider records the model it was built with; `await generate_json(..., light=True)` → recorded model `"small"`. (Follow how the file's existing tests clear `get_settings` and swap providers.)

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && python -m pytest tests/test_llm_service.py -q -k light`
Expected: FAIL with `AttributeError: _model`

- [ ] **Step 3: Implement** as in Interfaces; `_get_provider(light=False)` builds `cls(s.llm_key, _model(light))`.

- [ ] **Step 4: Run tests**

Run: `cd backend && python -m pytest tests/test_llm_service.py tests/test_lead_discovery.py tests/test_config.py -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add backend/app/core/config.py backend/app/services/llm_service.py backend/app/services/lead_discovery_service.py .env.example render.yaml backend/tests/test_llm_service.py
git commit -m "feat(llm): optional lighter model for the finder's query and judging steps"
```

---

### Task 4: Find more, and discover() takes exclusions

**Files:**
- Modify: `backend/app/models/lead.py` (`DiscoverIn.previous_job_id: str | None = None`)
- Modify: `backend/app/services/lead_discovery_service.py` (`discover` kwargs, result keys)
- Modify: `backend/app/prompts/lead_queries.md` (`$avoid_queries`)
- Modify: `backend/app/routers/leads.py` (`start_discover`)
- Test: `backend/tests/test_lead_discovery.py`, `backend/tests/test_lead_discovery_api.py`

**Interfaces:**
- Produces: `discover(job_id, company, product, body, ui, *, exclude_domains: Iterable[str] = (), avoid_queries: Sequence[str] = ()) -> dict`. The result dict gains `"product_id": str`, `"country_name": str`, and `"seen_domains": list[str]` = sorted(set(exclude_domains) | {domains of returned candidates}). Task 6 and 7 rely on these three keys.

- [ ] **Step 1: Write the failing tests** in `test_lead_discovery.py`:
  - `test_excluded_domains_skipped`: search returns `a.de`, `b.de`; `exclude_domains=["a.de"]` → only `b.de`; `seen_domains == ["a.de", "b.de"]`.
  - `test_avoid_queries_reach_the_prompt`: `avoid_queries=["nuts importer germany"]` → the `lead_queries` prompt text contains that string.
  - `test_result_carries_product_and_country_name`: result has `product_id == str(product["_id"])` and `country_name == body.country_name`.
  - `test_all_excluded_costs_nothing`: every result excluded → `reason == "no_results"`, qualify step skipped, company credits unchanged.
  In `test_lead_discovery_api.py`:
  - `test_find_more_uses_previous_job`: insert a done job for the producer with `result.seen_domains=["nuss.de"]`, `result.queries=["q1"]`; patch `ls.search` to return `nuss.de` and `neu.de`; POST discover with `previous_job_id` → finished job candidates only `neu.de`.
  - `test_find_more_rejects_foreign_and_running_jobs`: other producer's job id → 404; own job with `status="running"` → 409 `job_not_ready`; a job of kind other than `lead_discovery` → 409 `job_not_ready`.
  - `test_find_more_refused_for_demo`: demo company (set `is_demo_company: True` on the company row) with `previous_job_id` → 409 `not_for_demo`.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && python -m pytest tests/test_lead_discovery.py tests/test_lead_discovery_api.py -q -k "exclud or avoid or carries or find_more"`
Expected: FAIL

- [ ] **Step 3: Implement.** `discover` filters `results` by `known | set(exclude_domains)`; passes `avoid_queries` (list, may be empty) to the `lead_queries` context; the prompt gains `avoid_queries: $avoid_queries` and the line "If avoid_queries is not empty, write different queries that reach other companies." `start_discover`: when `previous_job_id` is set, refuse demo (409 `not_for_demo`, error key `errors.not_for_demo`), load it with `owned("jobs", ...)`, require `kind == "lead_discovery"` and `status == "done"` (else 409 `job_not_ready`), then call `discover(..., exclude_domains=prev.result.seen_domains, avoid_queries=prev.result.queries)`. Add `errors.not_for_demo` to both i18n files.

- [ ] **Step 4: Run tests**

Run: `cd backend && python -m pytest tests/test_lead_discovery.py tests/test_lead_discovery_api.py tests/test_i18n.py -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/lead.py backend/app/services/lead_discovery_service.py backend/app/prompts/lead_queries.md backend/app/routers/leads.py backend/tests/test_lead_discovery.py backend/tests/test_lead_discovery_api.py frontend/src/i18n/tr.json frontend/src/i18n/en.json
git commit -m "feat(finder): find more buyers without repeating the ones already shown"
```

---

### Task 5: Phone on buyers and the WhatsApp approval

**Files:**
- Modify: `backend/app/core/text.py` (`normalize_phone`)
- Modify: `backend/app/models/lead.py` (`LeadIn.phone`, `Mapping.phone`, new `PhoneIn`)
- Modify: `backend/app/routers/leads.py` (`add_lead`, `import_leads`, new `PATCH /{lead_id}/phone`)
- Modify: `backend/app/routers/public.py` (`RfqIn.phone`, saved on the RFQ lead)
- Modify: `backend/app/services/outreach_service.py` (`whatsapp_allowed`, `approve_and_send(..., channel)`)
- Modify: `backend/app/routers/messages.py` (approve body, approvals summary)
- Test: `backend/tests/test_whatsapp.py` (new), `backend/tests/test_leads.py`, `backend/tests/test_publish_rfq.py`, `backend/tests/test_ownership.py`

**Interfaces:**
- Produces:
  - `normalize_phone(raw: str) -> str` — already created in Task 1 (same rule); here it gains: "" for empty input, and raises `ValueError` when the digit count is outside 8–15 (`company_phones` catches it and skips the number).
  - `PhoneIn(BaseModel): phone: str = Field(default="", max_length=40)`; `PATCH /api/leads/{lead_id}/phone` → updated lead; 422 `validation_error` on a bad number.
  - `async def whatsapp_allowed(db, lead: dict) -> bool` — `lead.get("source") == "rfq"` or ≥1 message with `lead_id == str(lead["_id"])` and `direction == "inbound"`.
  - `approve_and_send(db, message_id, user, company, channel: Literal["email", "whatsapp"] = "email")`. With `"whatsapp"`: checked right after the do-not-contact check and before `claim_draft` — 409 `no_phone` if the lead has no phone, 409 `whatsapp_not_allowed` if `not await whatsapp_allowed(...)`; then the same claim, follow-up and daily-limit path; `deliver` is not called; `delivery_channel = "whatsapp"`.
  - `POST /api/messages/{id}/approve` accepts an optional JSON body `{"channel": "email" | "whatsapp"}` (no body = email).
  - `/api/approvals` lead summary gains `"phone": str` and `"whatsapp_ok": bool`.

- [ ] **Step 1: Write the failing tests** in new `test_whatsapp.py` (use the `producer` fixture and the follow-up tests' way of inserting a draft message):
  - `test_normalize_phone`: `"0049 89 1234567"` → `"+49891234567"`; `""` → `""`; `"12"` raises `ValueError`.
  - `test_whatsapp_approve_for_rfq_lead`: RFQ lead with phone + draft `rfq_answer` → approve `{"channel": "whatsapp"}` → 200, `status == "sent"`, `delivery_channel == "whatsapp"`, lead status `sent`; no email provider call (patch `outreach_service.deliver` to raise if called).
  - `test_whatsapp_allowed_after_inbound_reply`: `manual` lead with phone, one `inbound` message, a `reply` draft → whatsapp approve 200.
  - `test_whatsapp_refused_for_cold_lead_stays_draft`: `manual` lead with phone, no inbound, `cold` draft → 409 `whatsapp_not_allowed`; message still `draft`, `approved_at is None`.
  - `test_whatsapp_refused_without_phone`: RFQ lead without phone → 409 `no_phone`.
  - `test_approvals_lists_phone_and_whatsapp_ok`: RFQ lead with phone → `/api/approvals` message `lead.phone` set and `lead.whatsapp_ok is True`; cold manual lead → `False`.
  In `test_leads.py`: `test_add_lead_with_phone_normalised`, `test_add_lead_bad_phone_422`, `test_patch_phone`, `test_import_maps_phone` (a CSV with a `Tel` column mapped to `phone`; a bad phone row is skipped with reason `bad_phone`).
  In `test_publish_rfq.py`: `test_rfq_phone_saved_on_lead` (and a bad phone → 422).
  In `test_ownership.py`: add `("PATCH", "/api/leads/{lead_id}/phone"): {"phone": "+49401234567"}` to `SWEEP`.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && python -m pytest tests/test_whatsapp.py tests/test_leads.py tests/test_publish_rfq.py tests/test_ownership.py -q`
Expected: FAIL (missing names / 404 on new route / sweep entry not routed)

- [ ] **Step 3: Implement** per Interfaces. Error keys `errors.no_phone`, `errors.whatsapp_not_allowed`, `errors.bad_phone` (import reason label, follow how other import reasons are translated) in both i18n files.

- [ ] **Step 4: Run the full backend suite**

Run: `cd backend && python -m pytest -q > ../.superpowers/t5.log 2>&1; tail -5 ../.superpowers/t5.log`
Expected: all pass, 0 failed

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests frontend/src/i18n
git commit -m "feat(whatsapp): buyer phone numbers and approve-and-send on WhatsApp for buyers who wrote"
```

---

### Task 6: Saved searches (switch on weekly search)

**Files:**
- Create: `backend/app/services/saved_search_service.py`
- Create: `backend/app/routers/saved_searches.py` (prefix `/saved-searches`, included in `main.py` under `/api`)
- Create: `backend/app/models/saved_search.py`
- Test: `backend/tests/test_saved_searches.py` (new), `backend/tests/test_ownership.py`

**Interfaces:**
- Consumes: job result keys `product_id`, `country`, `country_name`, `buyer_type`, `seen_domains` (Task 4).
- Produces:
  - `PAID_PLANS = ("start", "pro", "house")`, `MAX_ACTIVE = 3`
  - `is_paid(company: dict) -> bool` — plan in `PAID_PLANS` and not demo.
  - `iso_week(now: datetime) -> str` — ISO week of the Turkish local date (`now` + 3 h), formatted `"%G-W%V"` e.g. `"2026-W50"`.
  - `async def save_from_job(db, company: dict, job: dict) -> dict` — job not `lead_discovery`/`done`, or its result has no `product_id` (jobs from before Task 4) → 409 `job_not_ready`; demo → 409 `not_for_demo`; unpaid → 402 `paid_plan_required`; same product+country+buyer_type exists → set `active: True`, union `seen_domains`; else insert. Cap counted before activating: 409 `saved_search_limit` when 3 are already active.
  - Document fields exactly as the spec: `company_id, product_id, country, country_name, buyer_type, active, created_at, last_run_at, last_run_week, last_job_id, last_result, seen_domains` plus `last_found: int` (verified buyers in the last run).
  - Routes: `GET /api/saved-searches` → list, each with `product_name` and `paused: bool` (= active and not `is_paid(company)`); `POST /api/saved-searches {"job_id"}` → 201 saved search; `PATCH /api/saved-searches/{id} {"active": bool}` → turning on re-checks plan and cap.

- [ ] **Step 1: Write the failing tests** in `test_saved_searches.py`:
  - `test_iso_week_uses_turkish_date`: `iso_week(datetime(2026, 12, 13, 22, 0, tzinfo=timezone.utc))` → `"2026-W51"` (Sunday 22:00 UTC is Monday 01:00 in Turkey); `datetime(2026, 12, 13, 20, 0, tzinfo=utc)` → `"2026-W50"`.
  - `test_trial_cannot_save_402`: a trial producer, a done job → 402 `paid_plan_required`.
  - `test_paid_saves_with_seen_domains`: set `billing.plan = "start"`; job result `seen_domains=["a.de"]` → 201, `active is True`, `seen_domains == ["a.de"]`.
  - `test_same_search_reactivates_and_unions`: save, PATCH inactive, save again from a job with `seen_domains=["b.de"]` → one doc, active, `seen_domains == ["a.de", "b.de"]`.
  - `test_fourth_active_refused`: three saved (different buyer types / countries) → fourth 409 `saved_search_limit`; after PATCH one inactive, the fourth saves.
  - `test_downgrade_pauses_not_deletes`: save on `start`, set plan `trial` → GET lists it with `paused: True`, `active: True`; PATCH `active: True` on trial → 402.
  - `test_demo_refused`: demo company → 409 `not_for_demo`.
  - `test_job_must_be_done_discovery`: running job → 409 `job_not_ready`.
  In `test_ownership.py`: add `("PATCH", "/api/saved-searches/{search_id}"): {"active": False}` to `SWEEP` (follow how SWEEP maps placeholder names to seeded ids; add a seeded saved search for the owner).

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && python -m pytest tests/test_saved_searches.py tests/test_ownership.py -q`
Expected: FAIL (module not found / 404)

- [ ] **Step 3: Implement** per Interfaces. Error keys `errors.paid_plan_required`, `errors.saved_search_limit` in both i18n files.

- [ ] **Step 4: Run tests**

Run: `cd backend && python -m pytest tests/test_saved_searches.py tests/test_ownership.py tests/test_i18n.py -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/saved_search_service.py backend/app/routers/saved_searches.py backend/app/models/saved_search.py backend/app/main.py backend/tests/test_saved_searches.py backend/tests/test_ownership.py frontend/src/i18n
git commit -m "feat(weekly): producers on paid plans can keep a buyer search running every week"
```

---

### Task 7: The weekly runner, digest email and last-run record

**Files:**
- Modify: `backend/app/services/saved_search_service.py` (`is_due`, `run_one_due`, digest)
- Create: `backend/app/routers/internal.py` (prefix `/internal`)
- Modify: `backend/app/core/config.py` (`cron_secret: str = ""`), `backend/app/main.py`, `.env.example` (`CRON_SECRET=`), `render.yaml` (`CRON_SECRET`, `sync: false`)
- Modify: `backend/app/routers/admin.py` (`/stats` gains `weekly_search`)
- Modify: `backend/app/routers/dashboard.py` (`leads.new_buyers`)
- Test: `backend/tests/test_weekly_search.py` (new), `backend/tests/test_dashboard.py`

**Interfaces:**
- Consumes: `discover(..., exclude_domains=...)` (Task 4), `is_paid`, `iso_week` (Task 6), `email_service.get_email_provider()` and its `send(to, subject, body, *, sender_name, reply_to, key, attachments)`.
- Produces:
  - `is_due(saved: dict, company: dict, week: str) -> bool` — active, `is_paid(company)`, `last_run_week != week`.
  - `async def run_one_due(db, now: datetime) -> dict` → `{"ran": str | None, "remaining": int}`. Order: first mark any doc with `last_result == "running"`, `last_run_week == week` and `last_run_at < now - 15 min` as `"error"`; pick one due doc (oldest `last_run_at` first, never-run first); set `last_run_week = week`, `last_result = "running"`, `last_run_at = now`; if the company cannot afford `lead_search` → `"no_credits"`; else create a `lead_discovery` job and `await discover(...)` inline with the owner's `ui_language` (default `"tr"`), `exclude_domains = saved.seen_domains`, `avoid_queries = []`; then `agent_steps.finish_job`, record `last_job_id`, `last_found` (= verified candidates), `last_result` (`"found"` when ≥1 candidate even if 0 are verified, `"nothing_new"` when `reason == "no_results"`, `"error"` when `reason == "search_unavailable"` or on exception), union `seen_domains` with the result's. Finally upsert `system` doc `_id: "weekly_search"` with `last_call_at = now`. `remaining` = due docs after this run.
  - Digest: after `"found"` with `last_found > 0` and an email provider configured, send to the owner's account email; subject/body in the owner's UI language (tr/en) with count, product name, country name and the link `{frontend_origin}/leads?find={job_id}`; key `weekly-{saved_id}-{week}`. A send failure is logged, never fails the run.
  - `POST /api/internal/weekly-search`: 404 when `cron_secret` is empty; 403 when header `X-Cron-Secret` does not match (`hmac.compare_digest`); else `run_one_due`.
  - Admin `/api/admin/stats` gains `"weekly_search": {"last_call_at": iso | None}`.
  - Dashboard `leads.new_buyers: {"count": int}` = verified candidates with `lead_id is None` across `last_job_id` jobs of this company's saved searches whose `last_run_week == iso_week(now)`.

- [ ] **Step 1: Write the failing tests** in `test_weekly_search.py` (patch `ls.search` / `ls.extract` as `test_lead_discovery.patch_search` does; set `CRON_SECRET` via `monkeypatch.setenv` + `get_settings.cache_clear()`):
  - `test_route_hidden_without_secret`: no `CRON_SECRET` → 404.
  - `test_route_rejects_wrong_secret`: wrong header → 403.
  - `test_runs_one_search_per_call`: two due searches → first call `ran` set, `remaining == 1`; second `remaining == 0`; third `ran is None`.
  - `test_same_week_not_rerun`: run, then call again the same week → `ran is None`, search patch called once.
  - `test_stale_running_marked_error_not_rerun`: a doc with `last_result="running"`, this week, `last_run_at` 20 min ago → after a call it is `"error"`, and it is not run.
  - `test_due_skips_unpaid_and_demo`: trial company and demo company searches → `remaining == 0`, nothing runs.
  - `test_no_credits_recorded_not_charged`: start plan with 0 plan and extra credits → `last_result == "no_credits"`, no job created.
  - `test_nothing_new_is_free`: every search result already in `seen_domains` → `"nothing_new"`, credits unchanged.
  - `test_found_records_and_charges`: two new verified buyers → `"found"`, `last_found == 2`, credits down by 5, `seen_domains` grew by 2, job is `done`.
  - `test_digest_sent_once_to_owner`: fake email provider records calls → one send to the owner's email containing `"2"` and `?find=`; with no provider → no error, no send.
  - `test_last_call_recorded_for_admin`: after a call, admin `/api/admin/stats` → `weekly_search.last_call_at` not None.
  In `test_dashboard.py`: `test_new_buyers_counts_unadded_verified_this_week` (2 verified + 1 unverified candidate, one already added → `count == 1`).

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && python -m pytest tests/test_weekly_search.py tests/test_dashboard.py -q`
Expected: FAIL

- [ ] **Step 3: Implement** per Interfaces.

- [ ] **Step 4: Run the full backend suite**

Run: `cd backend && python -m pytest -q > ../.superpowers/t7.log 2>&1; tail -5 ../.superpowers/t7.log`
Expected: all pass, 0 failed

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests .env.example render.yaml
git commit -m "feat(weekly): internal weekly-search route, producer digest and last-run record"
```

---

### Task 8: GitHub Actions weekly timer and owner setup notes

**Files:**
- Create: `.github/workflows/weekly-buyers.yml`
- Modify: `README.md` (a short "Weekly buyer search" setup section; create the section where deployment notes live)

**Interfaces:**
- Consumes: `POST /api/internal/weekly-search` → `{"ran", "remaining"}` (Task 7).

- [ ] **Step 1: Write the workflow**: `on: schedule: - cron: "0 5 * * 1"` and `workflow_dispatch`. One job, `ubuntu-latest`, `timeout-minutes: 120`, env `API_URL: ${{ secrets.API_URL }}`, `CRON_SECRET: ${{ secrets.CRON_SECRET }}`. One bash step: exit 0 with a notice if either secret is empty; loop at most 200 times: `curl -fsS --retry 5 --retry-connrefused --retry-delay 20 --max-time 300 -X POST -H "X-Cron-Secret: $CRON_SECRET" "$API_URL/api/internal/weekly-search"`, read `remaining` with `jq -r .remaining`, stop at 0; a curl failure fails the step.

- [ ] **Step 2: Check the YAML parses**

Run: `python -c "import yaml,sys; d=yaml.safe_load(open('.github/workflows/weekly-buyers.yml')); print(d[True]['schedule'] if True in d else d['on']['schedule'])"`
Expected: `[{'cron': '0 5 * * 1'}]`

- [ ] **Step 3: Write the README section**: the owner makes a long random value themselves (e.g. a password manager), adds `CRON_SECRET` in Render → kobi-gpt-api → Environment → Save and deploy, then adds `CRON_SECRET` and `API_URL` (`https://<render-service>.onrender.com`) under GitHub → Settings → Secrets and variables → Actions, and can test with Actions → Weekly buyer search → Run workflow. No value is written in the repo.

- [ ] **Step 4: Commit**

```bash
git add .github/workflows/weekly-buyers.yml README.md
git commit -m "ci: weekly buyer search timer every Monday 08:00 Turkey time"
```

---

### Task 9: Finder screen — phone, fit, find more, weekly switch, job by link

**Files:**
- Modify: `frontend/src/pages/leads/LeadFinder.tsx`
- Modify: `frontend/src/pages/leads/LeadsTable.tsx` (open the finder panel from `?find`)
- Create: `frontend/src/pages/leads/WeeklySearches.tsx`
- Modify: `frontend/src/pages/Dashboard.tsx` (new-buyers note on the leads card)
- Modify: `frontend/src/pages/admin/AdminStats.tsx` (last weekly run line)
- Modify: `frontend/src/i18n/tr.json`, `en.json`
- Test: `frontend/e2e/buyer-finder.spec.ts` (new)

**Interfaces:**
- Consumes: candidate `phone`, `fit`; `POST /api/leads/discover` with `previous_job_id`; `/api/saved-searches` (Task 6); `leads.new_buyers.count`, admin `weekly_search.last_call_at` (Task 7); dashboard `company` billing plan (read what `/api/dashboard` or `/api/billing` already returns for the plan).
- Produces: URL `/leads?find` opens the finder panel; `/leads?find=<job_id>` opens it showing that finished job's results (via `GET /api/jobs/{id}`).

Copy (tr / en):
- fit: "Uygunluk {{n}}/5 (tahmini)" / "Fit {{n}}/5 (estimated)"; tooltip "Yapay zekânın şirketin kendi sayfasına bakarak yaptığı tahmin." / "The AI's estimate from the company's own page."
- find more: "10 alıcı daha bul" / "Find 10 more buyers"
- weekly switch: "Her hafta yeniden ara" / "Search again every week"; locked: "Start planında: her pazartesi yeni alıcılar" / "On the Start plan: new buyers every Monday" + link to the plans page
- list results: found "Pazartesi {{n}} yeni alıcı bulundu" / "{{n}} new buyers found on Monday"; nothing_new "Yeni şirket çıkmadı" / "No new companies this week"; no_credits "Kredi yetmedi, arama yapılmadı" / "Not enough credits, no search this week"; error "Arama tamamlanamadı" / "The search did not finish"; paused "Durduruldu: haftalık arama ücretli planlarda" / "Paused: weekly search is on paid plans"
- dashboard: "Bu hafta {{n}} yeni alıcı bulundu" / "{{n}} new buyers found this week" (shown only when n > 0, via the leads ModuleCard `note` prop, linking to `/leads?find`)
- admin: "Haftalık arama son çalışma: {{date}}" / "Weekly search last ran: {{date}}", red when older than 8 days or never.

- [ ] **Step 1: Write the failing e2e test** `buyer-finder.spec.ts` (follow `followup.spec.ts` for login and API stubbing with `page.route`):
  - stub `/api/jobs/*` to return a done job with two candidates (one `fit: 5`, phone `+49401234567`; one unverified) → the finder opened by `/leads?find=<id>` shows "Uygunluk 5/5 (tahmini)" and the phone, and no fit on the unverified card;
  - "10 alıcı daha bul" posts `previous_job_id` (assert the request body);
  - with the plan stubbed as `trial` the weekly switch is disabled and the plans link is visible; with `start`, toggling it POSTs `/api/saved-searches`.

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx playwright test e2e/buyer-finder.spec.ts`
Expected: FAIL (text not found)

- [ ] **Step 3: Implement** the screens. "Find more" hidden for demo companies and when the shown job has no candidates. `WeeklySearches` lists saved searches with their last result, a switch per row, and a "Sonuçları gör" / "See results" link to `/leads?find=<last_job_id>`.

- [ ] **Step 4: Run lint, build and the e2e test**

Run: `cd frontend && npm run lint && npm run build && npx playwright test e2e/buyer-finder.spec.ts`
Expected: lint clean, build ok, test passes

- [ ] **Step 5: Commit**

```bash
git add frontend/src frontend/e2e/buyer-finder.spec.ts
git commit -m "feat(finder): fit, phone, find more and weekly search on screen"
```

---

### Task 10: WhatsApp on screen — approval, lead phone, forms

**Files:**
- Modify: `frontend/src/pages/approvals/ApprovalQueue.tsx`
- Modify: `frontend/src/pages/leads/LeadDetail.tsx` (show/edit phone), `LeadForm.tsx` (phone field), `CsvImport.tsx` (phone mapping), `types.ts`
- Modify: `frontend/src/storefront/RfqForm.tsx`, `frontend/src/storefront/strings.ts` (phone label + privacy text lists phone)
- Modify: `frontend/src/storefront/whatsapp.ts` only if its link builder needs exporting
- Modify: `frontend/src/i18n/tr.json`, `en.json`
- Test: `frontend/e2e/whatsapp.spec.ts` (new)

**Interfaces:**
- Consumes: `/api/approvals` `lead.phone`, `lead.whatsapp_ok`; approve body `{"channel": "whatsapp"}`; `PATCH /api/leads/{id}/phone`; RFQ `phone`; import mapping `phone` (Task 5).

Copy (tr / en):
- buttons: "Onayla ve E-postayla Gönder" / "Approve and send by email"; "Onayla ve WhatsApp'ta Gönder" / "Approve and send on WhatsApp"
- hint when phone exists but not allowed: "WhatsApp, size yazmış alıcılar için. İlk temas e-postayla." / "WhatsApp is for buyers who have written to you. First contact goes by email."
- after: "WhatsApp açıldı. Mesajı orada gönderin." / "WhatsApp opened. Send the message there."
- lead phone label: "Telefon / WhatsApp" / "Phone / WhatsApp"
- storefront form label (de/en at least, all storefront languages): de "Telefon / WhatsApp (optional), für Ihre Antwort", en "Phone / WhatsApp (optional), for our reply"; Turkish producer-side meaning "Telefon / WhatsApp (isteğe bağlı), size dönüş için".

- [ ] **Step 1: Write the failing e2e test** `whatsapp.spec.ts`: stub `/api/approvals` with one RFQ message whose lead has `phone: "+49401234567"`, `whatsapp_ok: true`, and one cold message with a phone and `whatsapp_ok: false`; stub the approve route. Assert: the first card shows both buttons; clicking "Onayla ve WhatsApp'ta Gönder" posts `{"channel":"whatsapp"}` and opens a popup whose URL starts with `https://wa.me/49401234567?text=`; the second card shows only the email button and the hint text.

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx playwright test e2e/whatsapp.spec.ts`
Expected: FAIL

- [ ] **Step 3: Implement.** The WhatsApp link: `wa.me/<digits without +>?text=<encoded body>` (body only, no subject), opened with `window.open(url, '_blank', 'noopener')` right after the approve call succeeds; reuse the builder in `storefront/whatsapp.ts`. Quote cards get no WhatsApp button.

- [ ] **Step 4: Run lint, build, this test and the whole e2e suite**

Run: `cd frontend && npm run lint && npm run build && npx playwright test`
Expected: all pass (same skips as before)

- [ ] **Step 5: Commit**

```bash
git add frontend/src frontend/e2e/whatsapp.spec.ts
git commit -m "feat(whatsapp): send approved messages on WhatsApp and collect buyer phones"
```
