# Native Turkish Copy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every Turkish text a producer reads in KOBİ-GPT (screens, PDFs, fallback texts, and AI output) sound like it was written by a Turkish professional, not translated by a machine.

**Architecture:** Mostly a copy-editing pass over `frontend/src/i18n/tr.json`, done section by section, and over the Turkish strings in the backend. A new test file pins the house style: one term per concept, no machine-translation tells, placeholders and fixed product phrases intact. One small code change appends a Turkish style block to every AI prompt so the AI's Turkish follows the same rules. Keys never change; English changes only where a feature is renamed or a Turkish fix changes the meaning.

**Tech Stack:** react-i18next JSON, FastAPI services, pytest, Playwright.

**Spec:** There is no separate spec document. The binding sources are:
- The owner's request (2026-12-10): "some parts sounds very AI made like 5. gün says sahibi ikisini onaylar. please check everything make it sounds native professional".
- AGENTS.md §3 (product principles; their fixed phrases stay).
- The style guide in Global Constraints below, which this plan derives from the two above.

## Global Constraints

### Tone
1. **Who is writing:** a Turkish export consultant writing to a small manufacturer. Address the reader as polite "siz". Avoid both stiff officialese and chatty slang.
2. **Sentences:** short and active, the verb at the end. Every sentence has a clear subject or is a clear imperative. Wrong: "GTİP önerisi ve uygun devlet destekleri çıkar." Right: "GTİP önerisi gelir, size uyan devlet destekleri listelenir."
3. **No machine-translation tells.**
   - Do not chain clauses with semicolons. Write two sentences instead; a single semicolon is allowed only where two short clauses truly belong together.
   - No em dash (" — ") inside sentences. A label shaped like "TASLAK — …" or "7318.15 — çelik cıvata" may keep it.
   - No word-for-word English idioms: "Hiçbir şey kaybolmadı", "X büyüyor" for "growing", "yanınızda", "tek amaç", "ve daha fazlası", "dünyaya açılan".
4. **Buttons and links.** Action buttons use the bare imperative ("Kaydet", "Gönder", "Tekrar dene"). Marketing calls-to-action use the polite imperative ("Ücretsiz hesap açın").
5. **Headings, menu items, tabs and badges use sentence case** ("Nakit planı", "Onay bekleyenler"). The exceptions are proper names and the fixed button label "Onayla ve Gönder".
6. **Error messages** say what happened and what to do next. They never blame the user (wrong: "Bu fotoğraf size ait değil").
7. **Legal pages** (`terms`, `privacy`, `refund`): fix grammar, punctuation and terminology only. Never change the meaning; a lawyer owns these texts.

### Glossary (one term per concept)

| Concept | Turkish (use) | Never in Turkish copy | English name |
|---|---|---|---|
| email | e-posta | mail, mektup | email |
| first-contact email | tanıtım e-postası | ilk temas mesajı, mektup | introduction email |
| lead / potential buyer | alıcı adayı | lead, müşteri adayı | potential buyer |
| RFQ | teklif talebi | teklif isteği | quote request |
| quote | fiyat teklifi (short form: teklif) | — | quote |
| readiness score | hazırlık puanı | skor | readiness score |
| fallback result | hazır şablon | yedek | template |
| deal won | satış gerçekleşti | anlaşma kazanıldı | deal won |
| accountant | mali müşavir | muhasebeci | accountant |
| AI | yapay zekâ | yapay zeka | AI |
| feature "Command Center" | İşletmem | Komuta Merkezi | My business |
| feature "Buyer Agent" | Alıcılar | Alıcı Ajanı, ajan | Buyers |
| feature "Compliance Guard" | Uyum ve GTİP | Mevzuat Bekçisi | Compliance & HS code |
| feature "Digital Storefront" | Vitrin | Dijital Vitrin | Storefront |

Unchanged terms: incentive → devlet desteği; customs broker → gümrük müşaviri; floor price → taban fiyat; draft → taslak; pipeline → satış süreci. These keep their current wording.

### Fixed phrases (must survive word for word)
- "Onayla ve Gönder"
- "GTİP (ürününüzün gümrük kodu)"
- "gümrük müşaviri" (in the GTİP warning)
- "tahmini" (on every estimate)
- "son doğrulama"
- "Siz onaylamadan hiçbir şey gitmez."

These e2e helper strings also stay, because `frontend/e2e/helpers.ts` signs in with them: "E-posta", "Şifre", "Giriş yap", "İhracat Panosu".

### Process rules
- **Keys never change.** Every `{{placeholder}}` stays exactly as it is.
- **English:** change `en.json` only for a feature renamed in the glossary, or where the Turkish fix changes the meaning (then English must say the same thing).
- **Tests:** when a test matches a Turkish string you changed, update the test to the new exact text. Never loosen it to a regex or a partial match.
- **Layout:** menu and nav labels stay within 24 characters. Do not make a button label longer than needed. 320 px phones must not scroll sideways (`landing.spec.ts` checks this).
- **Out of scope:**
  - Contract template text (`contract_templates.json`), which a lawyer owns.
  - Curated knowledge-base records (`kb_rules.json`, `kb_incentives.json`, `kb_hs_codes.json`), which are regulatory content with sources.
  - Buyer-facing German and English (samples, storefront, outreach fallbacks).
  - Demo company data (`companies.json`).

## Review Focus

1. **A changed label breaks a test or a layout.** The e2e tests use more than 100 Turkish locators, and a longer label can overflow a 320 px phone. Every task updates the tests it touches to the new exact text, and the fit test guards menu labels.
2. **A placeholder is dropped or renamed** (`{{count}}` shows up as raw braces). `test_same_placeholders_as_english` catches it.
3. **Rewording drifts the meaning of money, credit or legal text.** Today "ek krediler hiç bitmez" says extra credits "never run out", where the terms say they never expire. Task 5 pins the fixed sentence and checks that it agrees with `terms.sections.4.body`.
4. **A fixed product phrase disappears** during rewording ("Onayla ve Gönder", the gümrük müşaviri warning). `test_fixed_phrases_kept` catches it.
5. **An error message blames the user or leaves them stuck.** Task 6 pins `errors.bad_photo` and checks that every `errors.*` text says what to do next.

## Files

- Create: `backend/tests/test_copy_tr.py` (the style guards)
- Create: `backend/app/prompts/style/turkish.md` (style block for AI output)
- Modify: `frontend/src/i18n/tr.json`, plus `frontend/src/i18n/en.json` where renamed or where meaning changed
- Modify:
  - `backend/app/pdf_strings.json` (Turkish blocks only)
  - `backend/app/services/finance_service.py`
  - `backend/app/services/business_service.py`
  - `backend/app/services/ad_service.py`
  - `backend/app/routers/cash.py`
- Modify: `backend/app/services/llm_service.py:198` (`render_prompt` appends the style block)
- Modify: the e2e specs and backend tests that match changed strings (found by grep in each task)
- Create: `docs/copy-review/2026-12-10-turkish-copy.md` (before/after list for the owner)

---

### Task 1: Style guard tests

**Files:**
- Create: `backend/tests/test_copy_tr.py`

**Interfaces:**
- Consumes: `flat`, `load` from `backend/tests/test_i18n.py`.
- Produces: tests parametrized by group. A group is a `tr.json` top-level section name (`landing`, `leads`, …), `pdf` or `code`, so each later task runs `-k "<its sections>"`.

- [ ] **Step 1: Write the test file**

```python
"""Guards for the Turkish copy: one term per concept, no machine-translation tells, placeholders and fixed phrases intact."""
import json
import re
from pathlib import Path

import pytest

from tests.test_i18n import flat, load

APP = Path(__file__).resolve().parents[1] / "app"
CODE = ["services/finance_service.py", "services/business_service.py", "services/ad_service.py", "routers/cash.py"]
TR_LETTERS = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
LEGAL = ("terms", "privacy", "refund")


def _pdf_tr() -> dict:
    out = {}

    def walk(o, p, in_tr):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{p}.{k}", in_tr or k == "tr")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{p}.{i}", in_tr)
        elif in_tr and isinstance(o, str):
            out[p] = o

    walk(json.loads((APP / "pdf_strings.json").read_text(encoding="utf-8")), "pdf", False)
    return out


def _code_tr() -> dict:
    return {f"code.{f}:{i}": s for f in CODE
            for i, s in enumerate(re.findall(r'"([^"\n]*)"', (APP / f).read_text(encoding="utf-8"))) if TR_LETTERS.search(s)}


def turkish() -> dict:
    ui = {f"tr.{k}": v for k, v in flat(load("tr")).items() if not k.startswith("landing.samples.")}  # samples are buyer-language
    return {**ui, **_pdf_tr(), **_code_tr()}


def group(key: str) -> str:
    return key.split(".")[1] if key.startswith("tr.") else key.split(".")[0]


GROUPS = sorted({group(k) for k in turkish()})
BANNED = {  # pattern -> what to write instead
    r"\b[Mm]ektu[bp]": "e-posta / tanıtım e-postası",
    r"\b[Ll]ead": "alıcı adayı",
    r"\b[Mm]ail\b": "e-posta",
    r"[Tt]eklif isteğ": "teklif talebi",
    r"\b[Ss]kor": "puan",
    r"\b[Aa]jan(ı|lar|\b)": "the feature's plain name",
    r"Komuta Merkez": "İşletmem",
    r"Mevzuat Bekçi": "Uyum ve GTİP",
    r"Dijital Vitrin": "Vitrin",
    r"[Yy]edek kullan": "hazır şablon kullanıldı",
    r"[Hh]içbir şey kaybolmadı": "Bilgileriniz duruyor",
    r"ve daha fazlası": "drop it",
    r"[Yy]apay zeka\b": "yapay zekâ",
    r"[Mm]uhasebeci": "mali müşavir",
    r"[Aa]nlaşma kazanıl": "satış gerçekleşti",
    r"[İi]lk temas mesaj": "tanıtım e-postası",
}


def _in(name: str) -> dict:
    return {k: v for k, v in turkish().items() if group(k) == name}


@pytest.mark.parametrize("name", GROUPS)
def test_glossary(name):
    hits = [(k, v, use) for k, v in _in(name).items() for pat, use in BANNED.items() if re.search(pat, v)]
    assert not hits, hits


@pytest.mark.parametrize("name", GROUPS)
def test_no_semicolon_chains_or_dashes(name):
    if name in LEGAL:
        return
    bad = [(k, v) for k, v in _in(name).items()
           if v.count(";") > 1 or (re.search(r"\S — \S", v) and not re.match(r"^[\w.]+ — ", v))]
    assert not bad, bad


def test_same_placeholders_as_english():
    en = flat(load("en"))
    ph = lambda s: set(re.findall(r"\{\{\s*(\w+)", s))  # noqa: E731
    assert [k for k, v in flat(load("tr")).items() if ph(v) != ph(en[k])] == []


FIXED = ["Onayla ve Gönder", "GTİP (ürününüzün gümrük kodu)", "gümrük müşaviri", "tahmini", "son doğrulama",
         "Siz onaylamadan hiçbir şey gitmez.", "E-posta", "Şifre", "Giriş yap", "İhracat Panosu"]


def test_fixed_phrases_kept():
    text = "\n".join(flat(load("tr")).values())
    assert [p for p in FIXED if p not in text] == []


def test_menu_labels_fit():
    assert [(k, v) for k, v in flat(load("tr")).items() if k.split(".")[0] in ("nav", "menu") and len(v) > 24] == []
```

- [ ] **Step 2: Run it**

Run: `cd backend; .venv/Scripts/python.exe -m pytest -q tests/test_copy_tr.py`

Expected:
- FAIL for `test_glossary` and `test_no_semicolon_chains_or_dashes` in several groups (`landing`, `dashboard`, `leads`, …).
- PASS for `test_same_placeholders_as_english`, `test_fixed_phrases_kept` and `test_menu_labels_fit`. These three are guards that must stay green.
- If a guard fails now, fix the guard's data source, not the copy. Then save the failing list to the workspace as the task checklist.

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_copy_tr.py
git commit -m "test(copy): Turkish style guards"
```

---

### Task 2: First impressions (landing, sign-in, setup, frame)

**Sections:** `landing`, `auth`, `onboarding`, `common`, `nav`, `menu`, `dashboard`, `agent`, `alerts`, `demo`, `legal`.

**Files:**
- Modify: `frontend/src/i18n/tr.json` and `en.json` (renames only)
- Modify: `frontend/e2e/landing.spec.ts`, `redesign.spec.ts`, `demo-smoke.spec.ts`, `setup-draft.spec.ts`, `loose-ends.spec.ts`, plus any other file the grep in Step 3 finds

**Interfaces:**
- Consumes: Task 1 test groups.
- Produces: the feature names from the glossary ("İşletmem", "Alıcılar", "Uyum ve GTİP", "Vitrin"), which Tasks 3–5 reuse.

- [ ] **Step 1: Pin the owner's example in the landing test**

In `frontend/e2e/landing.spec.ts`, update the test `every sample is labelled and the example week says it is an example`. It must assert these exact strings, which are this task's fixed copy for `landing.week`:
- caption: "Örnek senaryodur, gerçek bir firma değildir. Süreler tahminidir."
- steps.2.what: "ABD ve Dubai'deki üç alıcı adayına tanıtım e-postası hazırlanır. Firma sahibi ikisini onaylayıp gönderir."

The other three steps are also fixed copy:
- steps.0.what: "Atölye ürününü Türkçe anlatır. İngilizce vitrini aynı gün hazır olur."
- steps.1.what: "GTİP önerisi gelir, atölyeye uyan devlet destekleri listelenir."
- steps.3.what: "Vitrinden ilk teklif talebi gelir."

Run: `cd frontend; E2E_PORT=5181 PYTHON=../backend/.venv/Scripts/python.exe npx playwright test e2e/landing.spec.ts -g "example week"`
Expected: FAIL (the old copy is still there).

- [ ] **Step 2: Rewrite the sections**

Rewrite every string in the sections above to the Global Constraints. These lines are fixed copy:
- `landing.hero.body`: "Ürününüzü Türkçe anlatın. KOBİ-GPT İngilizce vitrininizi, GTİP önerinizi ve alıcılara gidecek e-postaları hazırlar."
- `agent.failed`: "Bu adım şu an tamamlanamadı. Bilgileriniz duruyor, tekrar deneyebilirsiniz."
- `agent.state.fallback`: "hazır şablon kullanıldı"
- `dashboard.leads.summary_one` and `_other`: "{{count}} alıcı adayı, {{pending}} mesaj onayınızı bekliyor"
- `dashboard.compliance.score`: "Hazırlık puanı %{{score}}"
- `landing.markets.sub`: "{{n}} ülkeyi hedef pazar olarak seçebilirsiniz. Yeni vitrin dilleri yakında eklenecek."

Apply the glossary feature renames in `tr.json` and `en.json`. Leave `landing.samples.*` untouched.

- [ ] **Step 3: Update every test that matches a changed string**

Run: `git diff -U0 frontend/src/i18n/tr.json | grep '^-' | grep -v '^---'`. For each old value, grep it in `frontend/e2e` and `backend/tests`, then replace it with the new exact value.

- [ ] **Step 4: Run the checks**

Run:
- `cd backend; .venv/Scripts/python.exe -m pytest -q tests/test_i18n.py tests/test_copy_tr.py -k "landing or auth or onboarding or common or nav or menu or dashboard or agent or alerts or demo or legal or placeholders or fixed or fit"`
- `cd frontend; npm run build; E2E_PORT=5181 PYTHON=../backend/.venv/Scripts/python.exe npx playwright test`

Expected: all PASS, including `front page fits a 320 px phone`.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/i18n frontend/e2e backend/tests
git commit -m "copy(tr): native Turkish for landing, sign-in, setup and frame"
```

---

### Task 3: Sales screens

**Sections:** `leads`, `approvals`, `quotes`, `pipeline`, `reply`, `sample`, `pasteDraft`, `logistics`, `qr`, `photos`.

**Files:**
- Modify: `tr.json`, `en.json` (renames only)
- Modify: e2e and backend tests found by grep (likely `email-send.spec.ts`, `form-drafts.spec.ts`, `loose-ends.spec.ts`)

**Interfaces:**
- Consumes: the Task 2 feature names.
- Produces: nothing new.

- [ ] **Step 1: Run the failing guard**

Run: `pytest -q tests/test_copy_tr.py -k "leads or approvals or quotes or pipeline or reply or sample or pasteDraft or logistics or qr or photos"`
Expected: FAIL with this task's hit list.

- [ ] **Step 2: Rewrite the sections**

Fixed copy:
- `approvals.kind.cold`: "Tanıtım e-postası"
- `approvals.handed`: "E-posta uygulamanıza aktarıldı"
- `leads.reply.flags.upfront_payment`: "Alıcı ödemenin tamamını peşin istiyor. Bu, dolandırıcılıkta sık görülür. Akreditif veya kısmi ön ödeme önerin."

Keep "Onayla ve Gönder" exactly. Keep every `logistics.f.*` formula string unchanged except its Turkish words.

- [ ] **Step 3: Update matching tests**

Same method as Task 2 Step 3.

- [ ] **Step 4: Run the checks**

Run the Step 1 command, `tests/test_i18n.py`, and the full e2e suite.
Expected: all PASS.

- [ ] **Step 5: Commit** — `copy(tr): native Turkish for sales screens`

---

### Task 4: Preparation screens

**Sections:** `storefront`, `products`, `company`, `compliance`, `verify`, `impact`, `command`.

**Files:**
- Modify: `tr.json`, `en.json` (renames only)
- Modify: tests found by grep

**Interfaces:**
- Consumes: Task 2 names ("İşletmem" replaces "Komuta Merkezi" inside `command.*`).
- Produces: nothing new.

- [ ] **Step 1: Run the failing guard**

Run: `pytest -q tests/test_copy_tr.py -k "storefront or products or company or compliance or verify or impact or command"`
Expected: FAIL.

- [ ] **Step 2: Rewrite the sections**

`compliance.*` must keep "GTİP (ürününüzün gümrük kodu)", "son doğrulama", "gümrük müşaviri" and "tahmini" wherever they appear today. Fixed copy:
- `compliance.formula`: "Zorunlu maddeler 3, koşullu maddeler 2, önerilen maddeler 1 puan sayılır. Puan, işaretlediğiniz uygulanabilir maddelerin ağırlıklı yüzdesidir."

- [ ] **Step 3: Update matching tests**

Same method as before.

- [ ] **Step 4: Run the checks**

Run the Step 1 command, `test_i18n.py`, `tests/test_regai*.py`, and the full e2e suite.
Expected: all PASS.

- [ ] **Step 5: Commit** — `copy(tr): native Turkish for preparation screens`

---

### Task 5: Money, ads and contracts screens

**Sections:** `cash`, `finance`, `billing`, `account`, `ads`, `contracts`.

**Files:**
- Modify: `tr.json`, `en.json` (meaning sync)
- Modify: `frontend/e2e/billing.spec.ts`, `finance-advisor.spec.ts`, `ads.spec.ts`, `contracts.spec.ts`, plus others found by grep
- Test: `backend/tests/test_copy_tr.py`

**Interfaces:**
- Consumes: none.
- Produces: none.

- [ ] **Step 1: Pin the credit sentence**

Add to `test_copy_tr.py`:

```python
def test_credit_expiry_matches_terms():
    tr = flat(load("tr"))
    assert "Aylık plan kredileri ay sonunda sona erer. Ek kredilerin süresi dolmaz." in tr["billing.how"]
    assert "hiç bitmez" not in tr["billing.how"] and "süresizdir" in tr["terms.sections.4.body"]
```

Run: `pytest -q tests/test_copy_tr.py -k "credit or cash or finance or billing or account or ads or contracts"`
Expected: FAIL.

- [ ] **Step 2: Rewrite the sections**

- Fixed copy for `billing.how`: "Her yapay zekâ işlemi kredi kullanır. Kredi yalnızca işlem başarılı olursa düşer. Aylık plan kredileri ay sonunda sona erer. Ek kredilerin süresi dolmaz." Sync `en` "billing.how" to the same meaning.
- `finance.footer` keeps "mali müşavir".
- `contracts.*`:
  - keep "Şablon henüz hukukçu tarafından onaylanmadı." as written (the contract e2e asserts it);
  - keep every `contracts.checks.*` meaning;
  - fix only style.

- [ ] **Step 3: Update matching tests**

Same method as before.

- [ ] **Step 4: Run the checks**

Run the Step 1 command, `test_i18n.py`, and the full e2e suite.
Expected: all PASS.

- [ ] **Step 5: Commit** — `copy(tr): native Turkish for money, ads and contracts`

---

### Task 6: Errors, admin and legal pages

**Sections:** `errors`, `adminKb`, `adminRates`, `adminBilling`, `adminVerify`, `adminStats`, `admin`, `terms`, `privacy`, `refund`.

**Files:**
- Modify: `tr.json`
- Modify: `backend/tests/test_copy_tr.py`
- Modify: tests found by grep (likely `legal.spec.ts`, backend tests asserting `message_key` text)

**Interfaces:**
- Consumes: none.
- Produces: none.

- [ ] **Step 1: Pin the error rules**

```python
def test_errors_do_not_blame_and_say_what_next():
    errors = load("tr")["errors"]
    assert errors["bad_photo"] == "Bu fotoğraf bulunamadı. Lütfen yeniden yükleyin."
    assert not [k for k, v in errors.items() if "size ait değil" in v]
```

Run: `pytest -q tests/test_copy_tr.py -k "errors or admin or terms or privacy or refund"`
Expected: FAIL.

- [ ] **Step 2: Rewrite**

- `errors.*` and `admin*`: apply the full style guide. Every error ends with what the user can do, unless the action is obvious from a button next to it (for example "Tekrar dene").
- `terms`, `privacy`, `refund`: change grammar, punctuation and glossary terms only. Keep every `[placeholder in brackets]`.

- [ ] **Step 3: Update matching tests**

Same method as before.

- [ ] **Step 4: Run the checks**

Run the Step 1 command, `test_i18n.py`, and the full backend and e2e suites.
Expected: all PASS.

- [ ] **Step 5: Commit** — `copy(tr): native Turkish for errors, admin and legal pages`

---

### Task 7: Turkish in PDFs and backend fallbacks

**Groups:** `pdf`, `code`.

**Files:**
- Modify: `backend/app/pdf_strings.json` (only values under a `"tr"` key)
- Modify: `finance_service.py`, `business_service.py`, `ad_service.py`, `routers/cash.py` (Turkish string literals only)
- Test: backend tests that assert those strings (grep)

**Interfaces:**
- Consumes: none.
- Produces: none.

- [ ] **Step 1: Run the failing guard**

Run: `pytest -q tests/test_copy_tr.py -k "pdf or code"`
Expected: FAIL, or PASS if nothing is banned there. In both cases, read every listed string yourself; the guard only catches known patterns.

- [ ] **Step 2: Rewrite**

- Keep these contract header texts exactly, because the contract tests pin them:
  - "TASLAK — imzalamadan önce kontrol edin"
  - "Şablon henüz hukukçu tarafından onaylanmadı."
- In `finance_service.py`:
  - keep every number placeholder and the "%N kadarı" form;
  - do not touch `BANNED` or `month_name`, which are regexes and data, not copy.
- In `business_service.py`, the pulse fallbacks use "alıcı adayı" and "satış gerçekleşti". Fixed copy: "Bu hafta {won_7d} satış gerçekleşti" (keep the existing f-string variable).

- [ ] **Step 3: Run the checks**

Run: `pytest -q tests/test_copy_tr.py tests/test_finance_service.py tests/test_business*.py tests/test_pdf.py tests/test_contract_pdf.py tests/test_ads.py`
Expected: all PASS.

- [ ] **Step 4: Commit** — `copy(tr): native Turkish in PDFs and fallback texts`

---

### Task 8: Turkish style for AI output

**Files:**
- Create: `backend/app/prompts/style/turkish.md`
- Modify: `backend/app/services/llm_service.py` (`render_prompt`)
- Test: `backend/tests/test_llm_service.py`

**Interfaces:**
- Consumes: `render_prompt(name: str, context: dict) -> str`.
- Produces: the same signature. The output now ends with the style block.

- [ ] **Step 1: Write the failing test**

```python
def test_every_prompt_ends_with_the_turkish_style():
    out = render_prompt("admin_ping", {})
    assert out.rstrip().endswith((PROMPTS / "style" / "turkish.md").read_text(encoding="utf-8").rstrip())
    assert "tanıtım e-postası" in out and "alıcı adayı" in out
```

Import `PROMPTS` from `app.services.llm_service`.

Run: `pytest -q tests/test_llm_service.py -k turkish_style`
Expected: FAIL (the file is missing).

- [ ] **Step 2: Create `backend/app/prompts/style/turkish.md` with exactly this text**

```
Turkish style (applies to every Turkish text you write; ignore it when you write no Turkish):
- Write as a Turkish export consultant would write to a small manufacturer: short active sentences, the verb at the end, polite "siz".
- Use these words: e-posta (never mail or mektup), tanıtım e-postası, alıcı adayı (never lead), teklif talebi, fiyat teklifi, devlet desteği, gümrük müşaviri, mali müşavir, yapay zekâ, satış gerçekleşti.
- Do not chain clauses with semicolons, do not use em dashes, and do not translate English idioms word for word.
- No filler such as "tek amaç", "ve daha fazlası", "yanınızda", "dünyaya açılan".
```

- [ ] **Step 3: Make `render_prompt` append it**

Append `"\n\n" + <file text>` after `substitute`. Read the file once at import as a module constant `TURKISH_STYLE`.

- [ ] **Step 4: Run the checks**

Run: `pytest -q tests/test_llm_service.py tests/test_business_ledger.py` and then the full backend suite.
Expected: all PASS.

- [ ] **Step 5: Commit** — `feat(llm): Turkish style rules for AI-written Turkish`

---

### Task 9: Before/after list for the owner

**Files:**
- Create: `docs/copy-review/2026-12-10-turkish-copy.md`

**Interfaces:**
- Consumes: BASE, the commit before Task 2 (read it from the ledger).
- Produces: none.

- [ ] **Step 1: Generate the list**

Run from the repo root:

```bash
backend/.venv/Scripts/python.exe - <<'EOF'
import json, subprocess, sys
sys.path.insert(0, "backend")
from tests.test_i18n import flat
old = flat(json.loads(subprocess.check_output(["git", "show", "BASE:frontend/src/i18n/tr.json"]).decode("utf-8")))
new = flat(json.load(open("frontend/src/i18n/tr.json", encoding="utf-8")))
rows = [f"| `{k}` | {old[k]} | {new[k]} |" for k in new if old.get(k) != new[k]]
open("docs/copy-review/2026-12-10-turkish-copy.md", "w", encoding="utf-8").write(
    "# Türkçe metin değişiklikleri\n\nÖnce / sonra. Okuyup beğenmediğiniz satırı işaretleyin.\n\n| Anahtar | Önce | Sonra |\n|---|---|---|\n"
    + "\n".join(r.replace("\n", " ") for r in rows) + "\n")
print(len(rows), "changed strings")
EOF
```

Replace `BASE` with the commit hash. Expected: a few hundred changed strings.

- [ ] **Step 2: Run both full suites**

Run:
- `cd backend; .venv/Scripts/python.exe -m pytest -q`
- `cd frontend; npm run build; E2E_PORT=5181 PYTHON=../backend/.venv/Scripts/python.exe npx playwright test`

Expected: all PASS.

- [ ] **Step 3: Commit** — `docs(copy): before/after list of Turkish copy changes`
