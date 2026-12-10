# Business agents: ads studio, finance advisor, document drafter — design

Date: 2026-12-10. Owner's request (verbatim): "maximize the efficiency of the product with different agentic workflows fit for many
different business spectrums. I like the idea of 'an agent designing my ads, including the visuals' and 'an agent that manages my
finances and gives me financial advices' and 'an agent that creates legal documents with no mistake'". The owner asked Claude to make the product
decisions itself; every decision below marked **(call)** is Claude's and can be overridden.

## Why

Paying customers pay for work the app does for them. Today the app drafts storefronts, buyer messages, quotes and a weekly pulse.
These three agents cover the next jobs a 5–50 person producer pays an agency, an accountant or a lawyer for, and each one uses
data the app already holds (products and photos, cash plan, quotes and buyers). They work for every sector the app supports
(tekstil, gida, otomotiv_yan_sanayi, diger) because they read the producer's own records, not sector-specific rules.

## Principles carried over (AGENTS.md §3, non-negotiable)

- Human in the loop: no agent posts an ad, moves money or sends a document. Each one produces a draft the producer reviews,
  edits and downloads.
- No invented facts: every number an agent writes must come from the producer's records; a deterministic check drops text
  that carries any other number (same pattern as `business_service.check_narrative`).
- Honest output: estimates say "tahmini"; drafts say "taslak".
- Every AI step runs through `agent_steps.run_ai_step` with a template fallback, logs to `agent_runs`, and costs credits only on success
  (`billing_service`, new action prices below).
- Turkish first, English second, in every producer-facing string (tr.json / en.json parity is tested).

## Agent 1 — Ads studio ("Reklam Stüdyosu")

**What it does.** The producer picks a product, a target country and a format. The agent writes 3 ad text variants in the buyer's
language (with a Turkish translation so the producer understands it), and the app draws the ad image from the producer's own
product photo. The producer edits the text, sees the image redraw, and downloads the PNG to post on LinkedIn, Instagram,
Facebook or Google themselves.

**Decisions.**
- **(call) Visuals are composed, not AI-generated.** Pillow draws the real product photo, a colour band, the headline, the company
  name, "Made in Türkiye" and the call to action. Reasons: a B2B buyer must see the real product (an AI-invented product image is
  misleading and a complaint risk); no image-model cost or new provider; works with every LLM provider already supported.
  AI-generated backgrounds can be added later behind the same render function.
- **(call) Formats:** `square` 1080×1080 (Instagram, Facebook, LinkedIn feed), `story` 1080×1920, `landscape` 1200×628
  (LinkedIn/Facebook link ads, Google display).
- **(call) Text limits:** headline ≤ 40 chars, body ≤ 150 chars, call to action from a fixed list per language
  (`quote` "Teklif isteyin / Request a quote", `catalog`, `sample`, `visit` storefront), up to 5 hashtags, one `audience_note`
  (who to target, ≤ 200 chars, no numbers).
- **No posting.** No ad-account integration (Meta/Google/LinkedIn APIs need business verification and spend money); out of scope.
- **Price never appears.** `price_floor` is never sent to the LLM (existing `_has_private_price` guard).
- **Images are rendered on request**, not stored: Render's free plan has no disk, so stored files vanish. The ad document keeps the
  texts; `GET /api/ads/{id}/image?format=square` draws the PNG each time.
- **Credits:** `ad_copy` = 2 credits per generation (3 variants). Redrawing and editing are free.

## Agent 2 — Finance advisor ("Finans Danışmanı")

**What it does.** Once a week (or on demand) it reads the cash plan, receivables, payables, recurring costs, TCMB rates and the
product ledger, finds the money problems and opportunities, and explains each one in plain language with the next step and a link.

**Decisions.**
- **(call) Business finance only, never investment advice.** Investment advice (which currency, stock, fund or crypto to buy) needs
  an SPK licence in Türkiye and is out of scope. The advisor talks about collections, payment timing, currency exposure from the
  producer's own receivables and costs, margins, customer concentration and cash shortfalls. A fixed footer says: "Bu bir yatırım
  tavsiyesi değildir. Vergi, kredi ve finansman kararları için mali müşavirinize danışın."
- **(call) Findings are computed, AI only explains.** A pure function finds the issues with exact numbers; the LLM turns each finding
  into 1–2 sentences of advice that may use only that finding's numbers. Template sentences are the fallback.
- **(call) No free-text chat in v1.** A chat box invites investment and tax questions the app must not answer.
- **Findings (codes, triggers):**
  - `short_cash` — the forecast's first month with a negative balance (needs a cash snapshot).
  - `overdue` — overdue receivables total > 0.
  - `pay_soon_gap` — payables + recurring costs due in 14 days exceed receivables due in 14 days (TRY, at TCMB rates).
  - `fx_mismatch` — ≥ 60 % of open receivables are in EUR/USD while ≥ 60 % of costs in the next 3 months are in TRY.
  - `concentration` — one counterparty holds ≥ 50 % of open receivables (TRY) and there are ≥ 2 counterparties.
  - `low_margin` / `missing_cost` — from the product ledger (existing `LOW_MARGIN_PCT`).
  - `stale_snapshot` — snapshot older than 30 days.
  At most 6 findings, ordered by severity (`high` > `medium` > `info`).
- **Credits:** `finance_review` = 3 credits.

## Agent 3 — Document drafter ("Belge Hazırlayıcı")

**What it does.** From an approved quote or a buyer record, it prepares an export sales contract or a mutual NDA as a PDF in the
buyer's language and Turkish, fills every field from the app's records, and shows a check list of what it verified.

**Decisions.**
- **"No mistake" is met by design, not by trust in the AI.** No one can promise a document with no mistakes; the honest version is:
  - **(call) Legal text never comes from the LLM.** Clause text lives in fixed, versioned templates (`backend/app/seed/contract_templates.json`).
    Until an admin marks a template version as reviewed by a lawyer, every PDF carries "Şablon henüz hukukçu tarafından
    onaylanmadı" and the UI shows it.
  - **(call) The LLM only maps the producer's own notes** (e.g. "30 % peşin, kalanı konşimentoya karşı, 6 haftada teslim") to fixed choices
    (payment terms, incoterm, delivery weeks, governing law, dispute forum). Any number it returns must appear in the notes.
  - **(call) A deterministic checker** runs before the PDF exists: required fields present; total = quantity × unit price (to the cent);
    quote validity date not passed (a quote carries one currency, so mixing cannot happen); incoterm and payment terms from the allowed lists; seller and buyer names match the
    records; delivery weeks 1–52. Failed checks block the PDF and are shown in plain words.
  - Every PDF says "TASLAK — imzalamadan önce kontrol edin" in the header until the producer marks it final; marking final
    requires every check to pass.
- **(call) Document types v1:** `sales_contract` (needs an approved quote) and `nda` (needs a lead). Proforma invoice and packing list
  already exist (`pdf_service.trade_doc_pdf`) and stay as they are.
- **(call) Languages:** Turkish + the buyer's language (`de` or `en`), side by side. Other buyer languages get English.
- **Forum options:** `istac` (İstanbul Tahkim Merkezi), `icc` (ICC arbitration), `courts_tr` (seller's courts). Governing law
  options: `tr`, `cisg_tr` (CISG, Turkish law for gaps).
- **No sending, no e-signature in v1.** The producer downloads and signs; sending later goes through the approval queue.
- **Credits:** `document_draft` = 2 credits (only when the AI reads notes; filling from records alone is free).

## Plans

- `docs/superpowers/plans/2026-12-10-ads-studio.md`
- `docs/superpowers/plans/2026-12-10-finance-advisor.md`
- `docs/superpowers/plans/2026-12-10-contract-drafter.md` (user-facing name "Sözleşmeler"; code name `contracts`)

## Order

Each agent ships alone. Order **(call)**: 1 ads studio (most visible, every sector, helps the owner's own marketing),
2 finance advisor (smallest, reuses the cash plan), 3 document drafter (needs template text a lawyer should read before launch).

## Out of scope

Posting ads or ad spend; AI-generated product images; investment, tax or credit advice; a finance chat; e-signature;
sending documents; contract types beyond the two above; other countries' mandatory contract rules.

## Left to the builder

Exact colours and layout of the ad image within the fixed elements above; wording of template sentences; the UI placement within
the existing pages named in each plan.
