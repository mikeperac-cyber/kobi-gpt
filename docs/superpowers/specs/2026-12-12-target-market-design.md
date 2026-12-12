# One target market per company (Phase 1: remove the Germany bias)

Status: revision 2, for approval · 2026-12-12

## Why

KOBİ-GPT is for every Turkish business that wants customers abroad, not only those selling to Germany. Today
Germany is the hidden default everywhere: onboarding can only pick Germany, every lookup falls back to `"DE"`,
the storefront is built in German and English, outreach falls back to German, and the demo companies are German.
A company targeting France, the UAE or the US gets German defaults, or the wrong language, without being told.

## Two kinds of language (kept apart)

| | App UI language | Target-market language |
|---|---|---|
| What it covers | menus, buttons, dashboards, onboarding, the storefront editor's controls, every `tr.json`/`en.json` string | storefront copy, outreach emails, quotes, ads, trade documents |
| Who reads it | the producer | the foreign buyer |
| Set by | the producer's language toggle | the company's target market (`core/markets.py`) |
| Values | Turkish (primary), English (toggle) | the market's business language; English when no text exists for it |
| Changes with the market? | **never** (a Turkish company targeting Japan still uses the app in Turkish) | yes |

## Goals

- Each company has **one target market**, which it picks and can change at any time. **There is no default
  market:** not Germany, and not a made-up "Global" country. With no market set, the value is `null` ("unset").
- Every existing company's market is cleared to unset, including those that have Germany today.
- While the market is unset, the buyer finder, storefront generation, outreach drafting and sending, quotes, ads and
  compliance refuse to run. The UI blocks the flow and shows "Hedef pazarınızı seçin" / "Choose your target market",
  with the market select right there.
- Target-market text follows the market's language; when a language has no ready-made text, it falls back to English,
  never German or Turkish.
- App UI language: Turkish first, English as a toggle, with one clean place to add more languages later.
- The demo companies and all their data are deleted.

## Non-goals

- Several markets per company, or one storefront per market.
- New compliance rules. `kb_rules` stays as is (14 curated rules, all for DE); other markets show the existing
  "no curated rules for this country" message. No rule is invented.
- Ready-made fallback texts in new languages (French, Arabic, ...): the AI writes in the market language and the
  fallback is English.
- Auto-detecting the producer's language from the browser locale or IP address, and UI languages beyond Turkish and
  English. Only the hook is built (see App UI language).
- New demo companies or a demo walkthrough. Fresh demo companies in several markets come later, after this ships.
  Onboarding does not use the demo today, so nothing replaces it now.
- Buying-signal targeting (Phase 2) and the Assets module (Phase 3).

## Anti-goals

- Any fallback to `"DE"`, or any code path that guesses a market.
- A live storefront that silently changes language or breaks when the market is cleared or changed.
- A crash (KeyError) when a language without PDF or template strings is requested.
- Demo leftovers: special cases for demo companies left in the code after their data is gone.

## Approaches

1. **One market per company, unset by default; the storefront has a "local" slot plus English** (chosen).
   `SiteConfig.de` becomes `local` with `local_lang`. Old storefronts that still have `de` are read as
   `local` + `local_lang: "de"`, so storefront documents need no rewrite. English-language markets get only the
   English slot.
2. **One market per company; the storefront stores a map of languages** (`content: {lang: LocalizedContent}`).
   Cleaner for multi-market later, but the editor, public page and all four storefront prompts change shape: about
   twice the work for no visible gain today.
3. **A "Global" market value.** Rejected: a search has to target one country so its queries are in that country's
   language, and compliance rules are per country, so "Global" can't drive either.
4. **Several markets per company.** Rejected by the user: it needs one storefront per market.

The user chose one market per company, unset by default and changeable at any time. Approach 1 vs 2 was my call: it
keeps the storefront editor and public page in their current shape.

## Design

### Market list and target-market language (new)

- New `backend/app/core/markets.py`:
  - `MARKETS: dict[str, str]` maps every supported ISO-2 code to the market's primary business language, for every
    code in `frontend/src/data/countries.ts` `EXPORT_COUNTRIES` (42 codes). Examples: DE/AT/CH → de, FR → fr,
    NL → nl, US/GB/AU/CA → en, AE/SA/QA/KW/IQ/EG/MA/DZ/TN → ar, BR → pt, MX/CL/ES → es.
  - `market_language(code) -> str` returns "en" for unknown codes.
  - `CountryCode`: the type for API inputs, a `str` that must be a key of `MARKETS`.
  - `async def company_market(db, cid) -> str | None`: the company's market, or `None` when unset.
  - `async def require_market(db, cid) -> str`: the market, or HTTP 409 `market_unset`. Every blocked endpoint
    calls this.
- This map is used **only** for target-market text. Nothing in the app UI reads it.
- `countries.ts`: drop "DE first because it is the default market"; sort alphabetically. A backend test checks that
  `MARKETS` and `EXPORT_COUNTRIES` hold the same codes.

### Unset market: what refuses to run

Each of these calls `require_market` first and returns 409 `market_unset`:

| Feature | Endpoint(s) | Today's Germany fallback removed |
|---|---|---|
| Buyer finder (incl. find more, saved/weekly search) | `routers/leads.py` discover routes; `saved_search_service` skips companies with no market | `leads.py:104` |
| Storefront generate / regenerate / publish | `routers/storefronts.py`, `storefront_service.py:306,312` | storefront fixed to `"DE"` |
| Outreach draft, approve-and-send, follow-ups, reply drafts | `routers/messages.py`, `routers/leads.py` draft routes, `followup_service` (skips) | — |
| Quotes create / approve | `routers/quotes.py` | — |
| Ads | `routers/ads.py` (ad studio generate) | — |
| Compliance / readiness report | `routers/compliance.py:76` | `"DE"` |

Read-only places show the unset state instead of refusing:

- `routers/dashboard.py:32`: `country_code: null`; the dashboard shows the "Hedef pazarınızı seçin" card.
- `routers/business.py:74`: the ICP fallback leaves countries empty.
- `services/scoring.py:67`: no market → country points 0.
- **A public storefront stays live** while the market is unset, so foreign buyers can still send quote requests
  (RFQs). New RFQs are saved as leads as today; answering them is blocked until the producer picks a market.

The weekly buyer search (`saved_search_service`) skips companies with no market and does not charge them.

### Setting and changing the market

- `models/product.py:24` `MarketIn.country_code: Literal["DE"]` → `CountryCode | None`. Onboarding may finish
  without a market (unset); the market step offers every country and a "Sonra seçeceğim / I'll choose later" link.
- `routers/company.py:48-49`: insert the market row only when a code is given; `languages = [market_language(cc), "en"]`,
  de-duplicated (US → `["en"]`).
- New `PUT /api/market {country_code}` (owner only): upserts the market row and its languages. `country_code: null`
  clears it.
- Frontend:
  - `pages/onboarding/StepMarket.tsx`: all `EXPORT_COUNTRIES`, names from `countryName()`, nothing preselected.
  - `Wizard.tsx:69` sends the chosen code or `null`, never `'DE'`.
  - Firm page (`pages/company`): a "Hedef pazar / Target market" select calling `PUT /api/market`.
  - One shared `MarketGate` component: wraps the finder, storefront editor, outreach and quote buttons, ad studio and
    compliance; with no market it shows "Hedef pazarınızı seçin" / "Choose your target market" and the select inline,
    and hides the action.
  - 409 `market_unset` from any endpoint shows the same message (`errors.market_unset`).
- `pages/leads/LeadFinder.tsx:37`: the initial country is the company's market; no `'DE'` fallback.

### Clearing every existing market (one-time data change)

- A script `backend/app/seed/clear_markets.py`, run once against the live database: deletes every `markets` row.
  It prints counts before and after; it is idempotent.
- Storefronts are **not** deleted. Old German storefronts keep their text (`de` slot read as `local`/`de`) and stay
  live if published. Editing, regenerating or republishing them needs a market.
- Leads keep their own `country`; readiness reports keep the country they were made for.
- Run order: deploy the code first (so nothing falls back to DE), then run the script.

### Storefront (target-market language)

- `models/storefront.py`: `SiteConfig.de` → `local: LocalizedContent | None` plus `local_lang: str | None`; a
  `model_validator(mode="before")` maps legacy `de` → `local`, `local_lang="de"`. `MarketAdaptation.key_messages_de`
  → `key_messages_local` (legacy key accepted the same way). `:113` `lang: Literal["de","en"]` → `str` checked against
  the storefront's languages.
- `services/storefront_service.py`: lines 52, 63, 159 loop over the storefront's languages (`[local_lang, "en"]` or
  `["en"]`); line 145 template fallback `_TEMPLATES.get(local_lang)`, else English; line 187 `CTA` falls back to
  English "Request a quote"; lines 306, 312 find the storefront by `company_id` only and store `country` = current market.
- `routers/storefronts.py:25`: find by `company_id` only.
- Prompts `sf_content.md`, `sf_market_adaptation.md`, `sf_product_analysis.md`, `sf_regen_section.md`: "German" →
  `$local_lang` / `$country_name`; tone rule "B2B tone suited to $country_name buyers: precise, factual"; English only
  when `local_lang` is "en".
- `routers/public.py:99,111,115`: return `local`, `local_lang`, `en`; share page `lang` is any of the storefront's
  languages; `_LOCALE` falls back to `en_GB`.
- Frontend `storefront/types.ts`, `pages/storefront/Editor.tsx:24,35,85,96`, `StorefrontView`: content tabs are labelled
  with the content's language name (e.g. "Fransızca", "İngilizce"); the editor's own controls stay in the UI language.
- Market changed after the storefront was made: the editor shows "Vitrininiz {old} için hazırlandı. {new} için yeniden
  oluşturun." with the existing generate button; the published page stays as it is until regenerated and republished.

### Outreach, quotes, ads and trade documents (target-market language)

- `services/outreach_service.py:123` `buyer_language(country)` → `market_language(country)`.
- Every place that picks text by language falls back to English when that language is missing:
  `outreach_service.py:96` (quote cover), `outreach_fallback.json` users, `routers/quotes.py:132`
  (`STRINGS["quote"][lang]["file"]`: crashes today for "fr"), `pdf_service.py:187` (trade documents: same crash),
  `ad_service.py:18,66` (CTA and fallback copy), `followup_service.py:72` ("AW:" only for de).
- `routers/quotes.py:147` `if lang in ("de","en")` stays: it only picks which ready-made text exists.

### App UI language

- No change in behaviour: Turkish is the default, English is the toggle (`LanguageSwitch`, stored in
  `localStorage` and `users.ui_language`).
- The hook for later: one list, `frontend/src/i18n/languages.ts` `UI_LANGUAGES = ['tr', 'en'] as const`, used by
  `i18n/index.ts` (resources, `stored()`), `LanguageSwitch`, and mirrored by the backend `UiLanguage` type
  (`models/auth.py:46` `Literal["tr","en"]` → `Literal[*UI_LANGUAGES]` in one backend constant). `index.ts` gets a
  single `detect()` function that today returns the stored choice or 'tr'; browser-locale detection would replace its
  body later. No other file names a UI language directly.
- The 7 Germany texts and their English twins:
  - `onboarding.marketNote` → "Ürününüzü satmak istediğiniz ülkeyi seçin. İstediğiniz zaman değiştirebilirsiniz." /
    "Choose the country you want to sell to. You can change it any time."
  - `onboarding.markets.DE` (both files): removed; names come from `countryName()`.
  - Storefront step "Alman alıcı beklentilerine göre…" and its explanation → "hedef pazardaki alıcıların
    beklentilerine göre…" / "…the expectations of buyers in your target market".
  - The two demo texts ("Alman alıcı olarak…", "Bağlantı elemanı → Almanya"): deleted with the demo.
  - New: `errors.market_unset` and the `MarketGate` texts.

### Delete the demo companies

Code to delete:

- Backend: `routers/demo.py`, `services/demo_service.py`, the demo-company part of `seed/__init__.py` (KB rules and
  incentives seeding stay), `seed/data/demo_leads.json` and other demo-only seed files, the `demo_cache` restore in
  `agent_steps.py`, the demo branches in `lead_discovery_service.py` (sample queries), `billing_service.py`,
  `public.py:24,102-103,152` (demo rate limit, presenter WhatsApp phone), `account.py:65-66`, `dashboard.py`,
  `leads.py`, `messages.py`, `admin.py` (demo exclusion counts), `saved_search_service.py`; the
  `DEMO_WHATSAPP_PHONE` setting in `config.py` and `render.yaml`.
- Frontend: `pages/demo/DemoPage.tsx`, `demo/script.ts`, `components/DemoBadge.tsx`, `DemoGuide.tsx`,
  `demoGuideContext.ts`, their uses in `ProducerApp.tsx`, `AgentSteps.tsx`, `ApprovalQueue.tsx`, `LeadDetail.tsx`,
  `LeadsTable.tsx`, `Pipeline.tsx`, `QuoteBuilder.tsx` and the `types.ts` files, plus the demo i18n keys.
- Tests for the demo are deleted; tests that used demo companies as fixtures get plain companies.

Data to delete, by a one-time script `backend/app/seed/delete_demo.py` (run once, after the deploy): every company with
`is_demo_company: true`, its owner user, and every row with its `company_id` in every company-scoped collection.
The script lists them explicitly (today: `products`, `markets`, `storefronts`, `storefront_stats`, `classifications`,
`readiness_reports`, `leads`, `lead_imports`, `messages`, `quotes`, `contracts`, `ads`, `business_pulses`,
`finance_reviews`, `tasks`, `uploads`, `verifications`, `agent_runs`, `jobs`, `notifications`, `money_items`,
`recurring_costs`, `cash_imports`, `credit_ledger`, `credit_requests`, `saved_searches`, `demo_cache`), and a test
fails if a collection with a `company_id` field is missing from the list. Plus leads with `is_demo: true`. It prints counts per collection before deleting and asks for `--yes`.

The landing page samples (`pages/landing/SampleCarousel` etc.) are static illustrations, not company data, and stay.

## Constraints

- No invented compliance rules, tariffs or support amounts (AGENTS.md principle 2).
- Every new UI string exists in `tr.json` and `en.json`, Turkish first.
- Every AI step keeps its fallback; a missing language never breaks a page.
- Storefront documents are not rewritten; the two data scripts only delete rows and are run by hand, after the deploy,
  with their counts shown first.

## Tests (what proves it)

- No `"DE"` fallback or `is_demo` branch is left in `app/` (a grep test with no allow-list).
- A company with no market: dashboard `country_code: null`; finder, storefront generate, outreach draft, quote create,
  ad generate and compliance each return 409 `market_unset`; the weekly search skips it without charging.
- `PUT /api/market` sets the finder default and the next storefront's `local_lang`; `null` clears it; the published
  storefront is unchanged until republished.
- A French company: storefront generated with `local_lang: "fr"`; AI-down fallback is English; quote PDFs and trade
  documents for a French lead render in English with no KeyError.
- A US company: the storefront has only English.
- A legacy storefront with `de` loads as `local`/`local_lang: "de"` and saves back as `local`.
- Switching the app UI to English does not change any storefront, outreach or quote language.
- `MARKETS` and `EXPORT_COUNTRIES` hold the same codes; `UI_LANGUAGES` is the only list of UI languages.
- `clear_markets.py` and `delete_demo.py` on a mongomock database: right counts, idempotent, `delete_demo.py` deletes
  nothing without `--yes`.

## Left to the builder

- The language for countries with several (BE, CH, CA, IL): the most common business language, noted in `markets.py`.
- The Firm page layout for the market select and the look of `MarketGate`.
- Whether `PUT /api/market` lives in `routers/company.py` or a new `routers/market.py`.
