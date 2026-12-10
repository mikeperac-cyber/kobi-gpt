# Ads Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The producer gets 3 ad text variants in the buyer's language and a downloadable ad image drawn from their own product photo, in 3 formats.

**Architecture:** A pure `ad_service` builds the facts, checks the AI copy and draws the PNG with Pillow; `routers/ads.py` runs the AI step as a job
(`agent_steps`), stores texts in an `ads` collection and draws images on request (nothing stored on disk). A `/ads` page lets the producer
pick, edit, preview and download.

**Tech Stack:** FastAPI, Pydantic, Pillow (installed), `llm_service.generate_json`, React + react-i18next, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-10-business-agents-design.md` (Agent 1)

## Global Constraints

- Commands: backend tests `cd backend && .venv/Scripts/python.exe -m pytest -q`; e2e from `frontend/`:
  `PYTHON=C:/Users/MIKE/Documents/KOBI-GPT/backend/.venv/Scripts/python.exe npx playwright test`; `npm run build`; `npx oxlint`.
- Errors: `HTTPException(status, {"code": ..., "message_key": "errors.<code>"})`; every new code gets `errors.<code>` in tr.json and en.json.
- Every producer-facing string in tr.json and en.json (parity test `tests/test_i18n.py`). Turkish default.
- Prompt files include role, task, the exact JSON schema and the line "Do not invent facts that are not in the provided context."
- `price_floor` never reaches the prompt or the response.
- Every route with `{...}` in its path goes in `SWEEP` in `backend/tests/test_ownership.py`.
- Commit messages: conventional, no attribution lines. Do not push.

## Review Focus

- A product with no photo: the image still draws (colour block + product name), no 500.
- Long Turkish/German headline (40 chars, wide letters like "ĞÜŞİ"): text wraps inside the image, never overflows or gets cut mid-word.
- LLM returns a price, MOQ it doesn't have, or "50% off": that variant is dropped by the number check; all three dropped → template copy.
- A producer edits a variant to 300 chars: 422, not a broken image.
- Another company's ad id: 404 (ownership sweep).

---

### Task 1: Ad facts, copy schema, number check and fallback

**Files:**
- Create: `backend/app/models/ad.py`, `backend/app/services/ad_service.py`, `backend/app/prompts/ad_copy.md`
- Test: `backend/tests/test_ad_service.py`

**Interfaces:**
- Produces:
  - `CTAS = ("quote", "catalog", "sample", "visit")`, `FORMATS = {"square": (1080, 1080), "story": (1080, 1920), "landscape": (1200, 628)}`
  - `class AdVariant(BaseModel)`: `headline: str (max 40)`, `body: str (max 150)`, `body_tr: str (max 300)`, `cta: Literal[*CTAS]`, `hashtags: list[str] (max 5, each ≤ 30, no spaces)`
  - `class AdCopyOut(BaseModel)`: `variants: list[AdVariant] (1..3)`, `audience_note: str (max 200)`
  - `ad_facts(company: dict, product: dict, country: str) -> dict` — keys: `company_name, city, sector, certifications, founded_year, employee_count, product_name, product_description, material, unit, moq, buyer_language, country`. Never `price_floor`.
  - `check_copy(out: AdCopyOut, facts: dict) -> AdCopyOut` — drops a variant if any number in headline/body is not a number found in `json.dumps(facts)`; strips `#`, spaces and duplicates from hashtags; drops `audience_note` (→ "") if it has any digit.
  - `fallback_copy(facts: dict) -> AdCopyOut` — one variant from fixed sentences per `buyer_language` (`de`/`en`) with the product name, city and "Made in Türkiye", `cta="quote"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_facts_never_include_price():
    f = ad_service.ad_facts(COMPANY, {**PRODUCT, "price_floor": 9.5}, "DE")
    assert "price_floor" not in f and "9.5" not in json.dumps(f) and f["buyer_language"] == "de"

def test_number_check_drops_invented_numbers():
    out = AdCopyOut(variants=[V(headline="ISO 22000 Antep fıstığı"), V(headline="%50 indirim"), V(body="MOQ 500 kg")],
                    audience_note="Einkäufer in 3 Ländern")
    checked = ad_service.check_copy(out, ad_service.ad_facts(COMPANY, {**PRODUCT, "moq": 500}, "DE"))
    assert [v.headline for v in checked.variants] == ["ISO 22000 Antep fıstığı", V().headline]  # 2nd dropped, 3rd kept
    assert checked.audience_note == ""

def test_hashtags_cleaned():
    checked = ad_service.check_copy(AdCopyOut(variants=[V(hashtags=["#Pistachio", "made in turkey", "Pistachio"])], audience_note=""), FACTS)
    assert checked.variants[0].hashtags == ["Pistachio", "madeinturkey"]

def test_fallback_is_in_buyer_language():
    out = ad_service.fallback_copy(ad_service.ad_facts(COMPANY, PRODUCT, "DE"))
    assert out.variants[0].cta == "quote" and "Türkiye" in out.variants[0].body and len(out.variants[0].headline) <= 40
```
(`V(**kw)` = an `AdVariant` with valid defaults; `COMPANY`/`PRODUCT` = small dicts at the top of the test file: Bozkurt Gıda, Gaziantep, `certifications=["ISO 22000"]`, Antep fıstığı.)

- [ ] **Step 2: Run** `.venv/Scripts/python.exe -m pytest -q tests/test_ad_service.py` — Expected: FAIL (module missing).
- [ ] **Step 3: Implement** the models, `ad_service` functions and `prompts/ad_copy.md` (role: B2B export copywriter; write 3 variants in `buyer_language` with a Turkish `body_tr`; only numbers that appear in facts; no prices, discounts or superlatives like "the best"; CTA from the list; schema as in `AdCopyOut`). Reuse the `_NUM` regex style from `business_service`.
- [ ] **Step 4: Run** the tests — Expected: PASS.
- [ ] **Step 5: Commit** `feat(ads): ad facts, copy schema and number check`

### Task 2: Draw the ad image

**Files:**
- Modify: `backend/app/services/ad_service.py`
- Test: `backend/tests/test_ad_service.py`

**Interfaces:**
- Produces: `render_ad(variant: dict, fmt: str, photo: bytes | None, company_name: str, lang: str) -> bytes` (PNG) and `wrap(text: str, font, max_width: int, max_lines: int) -> list[str]`.
- Layout (fixed elements, spec): product photo cover-cropped into the top ~62 % (square/landscape: left 55 % for landscape); a band in `#0F3D3E` with the
  headline (NotoSans-Bold, `backend/app/assets/fonts/`), body (NotoSans-Regular, max 3 lines), the CTA label as a `#E8833A` pill
  (labels per language in a dict in `ad_service`: de "Angebot anfordern"/"Katalog ansehen"/"Muster anfragen"/"Shop besuchen", en "Request a quote"/
  "See the catalogue"/"Request a sample"/"Visit our shop", tr "Teklif isteyin"/"Kataloğu görün"/"Numune isteyin"/"Vitrini ziyaret edin"),
  then the company name and "Made in Türkiye". No photo → solid `#CFE3E1` block with the product name centred.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("fmt", ["square", "story", "landscape"])
def test_render_sizes(fmt):
    png = ad_service.render_ad(VARIANT, fmt, PHOTO_BYTES, "Bozkurt Gıda", "de")
    assert Image.open(io.BytesIO(png)).size == ad_service.FORMATS[fmt]

def test_render_without_photo():
    assert Image.open(io.BytesIO(ad_service.render_ad(VARIANT, "square", None, "Bozkurt Gıda", "tr"))).format == "PNG"

def test_wrap_keeps_words_and_width():
    font = ImageFont.truetype(str(FONTS / "NotoSans-Bold.ttf"), 64)
    lines = ad_service.wrap("Geröstete Pistazien aus Gaziantep ĞÜŞİ", font, 900, 3)
    assert all(font.getlength(l) <= 900 for l in lines) and " ".join(lines).startswith("Geröstete Pistazien")
```
(`PHOTO_BYTES` = a 400×300 PNG made with Pillow in the test.)

- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** with `PIL.Image`, `ImageDraw`, `ImageFont.truetype`, `ImageOps.fit` for the crop. `wrap` breaks on spaces; a word longer than the width is cut with "…"; the last allowed line ends with "…" when text remains.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(ads): draw ad images from the product photo`

### Task 3: Ads API, credits and data lifecycle

**Files:**
- Create: `backend/app/routers/ads.py`; Modify: `backend/app/main.py`, `backend/app/services/billing_service.py` (`DEFAULT_PRICES["ad_copy"] = 2`),
  `backend/app/routers/account.py` (`ads` in `EXPORT`), `backend/app/services/demo_service.py` (`ads` in `ACTIVITY`), `backend/tests/test_ownership.py`
- Test: `backend/tests/test_ads.py`

**Interfaces:**
- Consumes: Task 1 and 2 functions; `agent_steps.create_job/run_ai_step/finish_job/spawn`; `billing_service.require`; `outreach_service.buyer_language`.
- Produces (all `current_company`-scoped, under `/api/ads`):
  - `POST /api/ads` `{product_id, country (ISO2)}` → `{"job_id"}`; job steps `["facts", "copy"]`; result `{"ad": <doc>}`. Fails fast with 402 `no_credits`.
  - `GET /api/ads` → latest 50 of the company's ads, newest first.
  - `GET /api/ads/{ad_id}` → the doc.
  - `PATCH /api/ads/{ad_id}` `{variants: list[AdVariant]}` → re-runs `check_copy`'s length/hashtag cleaning (not the number check: the producer may write numbers) and saves.
  - `GET /api/ads/{ad_id}/image?variant=0&format=square` → `image/png` with `Content-Disposition: attachment; filename="ad-<format>.png"`; photo read with `get_storage().read(product.photos[0])`.
  - `DELETE /api/ads/{ad_id}` → 204.
- Doc: `{company_id, product_id, country, language, variants, audience_note, source: "llm"|"template", created_at}`.

- [ ] **Step 1: Write the failing tests**: `test_generate_ad_job_charges_two_credits` (FakeLLM returns 3 valid variants → doc has 3 variants, balance 58); `test_llm_failure_gives_template_and_no_charge`; `test_image_png_and_variant_index_out_of_range_404`; `test_patch_rejects_long_headline_422`; `test_other_company_ad_is_404`; `test_delete_account_removes_ads`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** the router (pattern: `routers/business.py` `make_pulse`), register it in `main.py`, add the price, collection lists and SWEEP entries for the 4 `{ad_id}` routes. Add `errors.product_not_found` only if not already present.
- [ ] **Step 4: Run** the full backend suite — Expected: all pass.
- [ ] **Step 5: Commit** `feat(ads): ads API, credits and data lifecycle`

### Task 4: Ads Studio page

**Files:**
- Create: `frontend/src/pages/ads/AdsPage.tsx`; Modify: `frontend/src/App.tsx` (route `/ads`), `frontend/src/components/frame/menu.ts`
  (`{ to: '/ads', key: 'menu.ads' }` in `menu.groupSales`), `frontend/src/i18n/tr.json`, `en.json` (`ads.*`, `menu.ads`, `billing.actions.ad_copy`)
- Test: `frontend/e2e/ads.spec.ts`

**Interfaces:**
- Consumes: Task 3 routes; `useJob`, `AgentSteps`, `Select`, `Button`, `Card`, `Field`, `Input`, `Textarea`, `EXPORT_COUNTRIES`, `countryName`.
- Page: product + country pickers and "Reklam hazırla" (Prepare ads) → job progress → 3 variant cards, each with editable headline/body,
  Turkish translation shown under the body ("Türkçesi: …"), CTA select, hashtags, a format switch (Kare / Hikâye / Yatay), an `<img>` preview from the
  image URL (cache-busted after save), "Kaydet" and "İndir (PNG)". Above the list: the audience note labelled "Kime gösterin" and a fixed line:
  "Reklamı siz yayınlarsınız; KOBİ-GPT hiçbir yerde sizin adınıza paylaşım yapmaz."
- Strings TR (exact): menu `"Reklam Stüdyosu"`, title `"Reklam Stüdyosu"`, button `"Reklam hazırla"`, EN `"Ads Studio"`, `"Prepare ads"`.

- [ ] **Step 1: Write the failing e2e**: log in as `bozkurt@demo.local`, open "Reklam Stüdyosu" from the menu, mock `POST /api/ads` + the job to return 3 variants,
  assert 3 cards, edit a headline, save (assert PATCH body), switch to "Yatay" and assert the preview `src` contains `format=landscape`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** the page and strings.
- [ ] **Step 4: Run** the e2e file, then `npm run build`, `npx oxlint`, the full e2e suite and `tests/test_i18n.py` — Expected: all pass.
- [ ] **Step 5: Commit** `feat(ads): Ads Studio page`
