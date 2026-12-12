# One target market per company (Phase 1: remove the Germany bias)

Status: draft for approval · 2026-12-12

## Why

KOBİ-GPT is for every Turkish business that wants customers abroad, not only those selling to Germany. Today
Germany is the hidden default everywhere: onboarding can only pick Germany, every lookup falls back to `"DE"`,
the storefront is built in German and English, and outreach falls back to German. A company targeting France,
the UAE or the US gets German defaults, or the wrong language, without being told.

## Goals

- Each company has **one target market**, which it picks at onboarding and can change at any time.
- Everything that depends on the market follows it: the buyer finder's default country, the storefront language,
  outreach and quote language, compliance, lead scoring and the dashboard.
- No code path falls back to Germany. With no market set, the app asks the producer to choose one.
- When a language has no ready-made fallback text, the app uses English, never German.

## Non-goals

- Several markets per company, or one storefront per market (possible later; see Approaches).
- New compliance rules. `kb_rules` stays as is (14 curated rules, all for DE). Other markets show the existing
  "no curated rules for this country" message. No rule is invented.
- Fallback texts written in new languages (French, Arabic, ...). The AI writes in the market language; when it
  fails, the fallback is English.
- Buying-signal targeting (Phase 2) and the Assets module (Phase 3).

## Anti-goals

- A live storefront that silently switches language or breaks when the market changes.
- A crash (KeyError) when a language without PDF or template strings is requested.
- Existing companies losing their setup. They target Germany today and keep it until they change it.

## Approaches

1. **One market per company; the storefront has a "local" slot plus English** (chosen). `SiteConfig.de` becomes
   `local` with `local_lang` (the market language). Old storefronts that still have `de` are read as
   `local` + `local_lang: "de"`, so the database needs no migration. When the market language is English
   (US, GB, AU, CA ...), the site has only the English slot.
2. **One market per company; the storefront stores a map of languages** (`content: {lang: LocalizedContent}`).
   This is cleaner for multi-market later, but the editor, the public page and all four storefront prompts change
   shape. It is about twice the work for no visible gain today.
3. **Several markets per company.** Rejected by the user: it needs one storefront per market.

The user chose one market per company, changeable at any time. Approach 1 vs 2 was my call: approach 1 keeps the
storefront editor and public page in their current shape.

## Design

### Market list and language (new)

- New `backend/app/core/markets.py`:
  - `MARKETS: dict[str, str]` maps each supported ISO-2 country code to the market's primary business language,
    for every code in `frontend/src/data/countries.ts` `EXPORT_COUNTRIES` (42 codes). Examples: DE/AT/CH → de,
    FR → fr, NL → nl, US/GB/AU/CA → en, AE/SA/QA/KW/IQ/EG/MA/DZ/TN → ar, BR → pt, MX/CL/ES → es.
  - `market_language(code) -> str` returns "en" for unknown codes.
  - `CountryCode` is the type for API inputs: a validated `str` that must be a key of `MARKETS`.
- `countries.ts`: drop the comment "DE first because it is the default market" and sort the list alphabetically
  (or by region). A backend test checks that both lists hold the same codes.

### Where the market is read (no more `"DE"` fallback)

One helper, `async def company_market(db, cid) -> str | None` in `markets.py`, replaces these lookups and returns
`None` when no market is set:

| File:line today | Change |
|---|---|
| `routers/business.py:74` | use `company_market`; with `None`, the ICP fallback says "pick a market" |
| `routers/compliance.py:76` | `None` → 409 `market_unset` (UI shows "choose your target market") |
| `routers/dashboard.py:32` | `country_code` may be `null` |
| `routers/leads.py:104` | `default_cc` may be `null` (CSV import keeps a lead's own country) |
| `services/scoring.py:67` | `None` → country points 0 |

### Onboarding and changing the market

- `models/product.py:24` `MarketIn.country_code: Literal["DE"]` → `CountryCode`.
- `routers/company.py:48-49`: `languages = [market_language(cc), "en"]`, de-duplicated (US → `["en"]`).
- New `PUT /api/market {country_code}` in `routers/company.py`: owner only; upserts the market row and its languages.
- Frontend:
  - `pages/onboarding/StepMarket.tsx`: all `EXPORT_COUNTRIES` can be picked, with names from `countryName()`
    and no preselection; the step cannot continue without a choice.
  - `Wizard.tsx:69` sends the chosen code instead of `'DE'`.
  - The Firm page (`pages/company`) gets a "Hedef pazar / Target market" select that calls `PUT /api/market`.
- Existing companies keep their `DE` market row (my call: they chose Germany when it was the only option; reset
  would break their storefront and reports).

### Buyer finder

- `pages/leads/LeadFinder.tsx:37`: initial country `''`, then the company's market from `/api/dashboard`; with no
  market, the country select shows "Hedef pazarınızı seçin" and search is disabled until one is chosen.
- `buyer_type` default and everything else stay.

### Storefront

- `models/storefront.py`: `SiteConfig.de` → `local: LocalizedContent | None`, plus `local_lang: str | None`. A
  `model_validator(mode="before")` maps legacy `de` → `local`, `local_lang="de"`. `MarketAdaptation.key_messages_de`
  → `key_messages_local` (legacy key accepted the same way). `models/storefront.py:113` `lang: Literal["de","en"]`
  → `str` checked against the storefront's languages.
- `services/storefront_service.py`:
  - lines 52, 63, 159: loop over the storefront's languages (`[local_lang, "en"]` or `["en"]`) instead of `("de","en")`.
  - line 145: the template fallback uses `_TEMPLATES.get(local_lang)`, else English.
  - line 187 `CTA`: add only de/en; other languages get the AI's CTA, else English "Request a quote".
  - lines 306, 312: find the storefront by `company_id` only; store `country` = current market.
- `routers/storefronts.py:25`: find by `company_id` only. Generating a storefront with no market set → 409
  `market_unset` (the UI sends the producer to the market select).
- Prompts `sf_content.md`, `sf_market_adaptation.md`, `sf_product_analysis.md`, `sf_regen_section.md`: replace
  "German" with `$local_lang` / `$country_name`. The tone rule becomes "B2B tone suited to $country_name buyers:
  precise, factual". When `local_lang` is "en", ask for English only.
- `routers/public.py:99,111,115`: return `local`, `local_lang` and `en`; the share page `lang` is any of the
  storefront's languages; `_LOCALE` falls back to `en_GB`.
- Frontend `storefront/types.ts`, `pages/storefront/Editor.tsx:24,35,85,96`, `StorefrontView`: tab and switch
  labels come from `countryName`/the language name, not the fixed "Almanca" tab.
- **Market changed after the storefront was made:** the editor shows "Vitrininiz {old} için hazırlandı. {new} için
  yeniden oluşturun." with the existing generate button. The published page stays live and unchanged until the
  producer regenerates and publishes again.

### Outreach, quotes and ads

- `services/outreach_service.py:123` `buyer_language(country)` → `market_language(country)`.
- Every place that picks text by language falls back to English when the language is missing:
  `outreach_service.py:96` (quote cover), `seed/data/outreach_fallback.json` users, `routers/quotes.py:132`
  (`STRINGS["quote"][lang]["file"]`: **crashes today for "fr"**), `pdf_service.py:187` (trade documents, same crash),
  `ad_service.py:18,66` (CTA and fallback copy), `followup_service.py:72` ("AW:" only for de).
- `routers/quotes.py:147` `if lang in ("de","en")` stays: it only picks which ready-made text exists.

### UI text (7 strings, each with its English twin in `en.json`)

- `onboarding.marketNote` ("İlk pazarımız Almanya…") → "Ürününüzü satmak istediğiniz ülkeyi seçin. İstediğiniz
  zaman değiştirebilirsiniz." / "Choose the country you want to sell to. You can change it any time."
- `onboarding.markets.DE` (twice, TR and EN files): removed; names come from `countryName()`.
- Storefront step text "Alman alıcı beklentilerine göre…" and its explanation → "hedef pazardaki alıcıların
  beklentilerine göre…".
- Demo texts ("Alman alıcı olarak…", "Bağlantı elemanı → Almanya") → "yabancı alıcı olarak…" and
  "Bağlantı elemanı → hedef pazar". The demo companies themselves keep their DE market, because their seeded data
  is German.

## Constraints

- No invented compliance rules, tariffs or support amounts (AGENTS.md principle 2).
- Bilingual UI, Turkish first: every new string exists in `tr.json` and `en.json`.
- Every AI step keeps its fallback; a missing language never breaks a page.
- No database migration: legacy storefront fields are read through the validator.

## Tests (what proves it)

- No `"DE"` fallback is left in `routers/` and `services/` (a grep test over `app/`, with an allow-list for seed
  and demo data).
- A company with no market gets `country_code: null` on the dashboard and 409 `market_unset` on compliance.
- `PUT /api/market` changes the finder default and the next storefront's `local_lang`; the published storefront is
  unchanged until it is republished.
- A French company: the storefront is generated with `local_lang: "fr"`; the AI-down fallback is English; quote PDFs
  and trade documents for a French lead render in English (no KeyError).
- A US company: the storefront has only English.
- A legacy storefront document with `de` loads as `local` / `local_lang: "de"` and saves back as `local`.
- The backend `MARKETS` and frontend `EXPORT_COUNTRIES` hold the same codes.

## Left to the builder

- The exact language for countries with several (BE, CH, CA, IL): pick the most common business language and note it.
- The Firm page layout for the market select.
- Whether `PUT /api/market` lives in `routers/company.py` or a new `routers/market.py`.
