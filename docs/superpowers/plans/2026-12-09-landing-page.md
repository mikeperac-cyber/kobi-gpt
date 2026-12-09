# Public Front Page (Landing) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Signed-out visitors at `/` see a bilingual front page that explains KOBİ-GPT for many products and markets and leads them to sign up. Signed-in users still get Ana sayfa.

**Architecture:**
- A `HomeGate` route element at `/` decides after the session check.
  - Signed out: it renders `<Landing/>`.
  - Otherwise: it renders the normal `<Layout/>`, whose outlet holds `ProtectedRoute → Dashboard`.
- The landing page lives in `src/pages/landing/`. It has its own top bar and footer, and its sample screens are built from the app's UI parts and tokens.
- It renders inside `ProducerApp`, so it inherits `.producer`.

**Tech Stack:** React 19, Vite 8, Tailwind v4 tokens from step 1 (`deep`, `cream`, `ink`, `muted`, `accent`, `accent-hover`, `line`, `field`, `success`, `logo`, `font-serif`), react-i18next, react-router 7, Playwright e2e.

**Spec:** `docs/superpowers/specs/2026-12-09-landing-page-design.md`. Its "The page, top to bottom" section fixes the order and the Turkish copy, and its "Claude's calls" section is binding.

## Global Constraints

- **Copy:** every text exists in Turkish (default) and English, under one new top-level `landing` object in `src/i18n/tr.json` and `en.json`. Turkish copy is verbatim from the spec where the spec quotes it. English is natural, not literal.
- **No invented facts:**
  - No numbers except `EXPORT_COUNTRIES.length`.
  - No customers, quotes or results.
  - Every sample card carries the label `ÖRNEK EKRAN` / `SAMPLE SCREEN`.
  - The example week carries "Örnek senaryo — gerçek bir firma değildir. Süreler tahminidir."
- **Claims:**
  - Nothing claims more than the app does today. In particular, no paperwork checklist, and no storefront language other than English and German as available.
  - Français, Español, العربية and Русский appear only marked `yakında` / `coming soon`.
- **Self-hosted only:** no external images, fonts or scripts. Inline SVG and CSS gradients only. No new dependency.
- **Untouched areas:** buyer storefronts (`/s/...`) and all signed-in screens are unchanged. `/login`, `/register` and `/privacy` are unchanged.
- **Accessibility:**
  - One `h1`; sections use `h2`.
  - A skip link to `#main`.
  - `min-h-11` touch targets and visible focus outlines.
  - On teal, use `#CFE3E1`/`#8FB3B0`/white text and the `on-teal` class for white focus.
  - Never use `slate-300`/`slate-400` for text.
- **Layout:** no sideways scroll from 320 px wide up.
- **Commits:** no attribution lines. Do not push.

## Review Focus

1. **Signed-in user flash:** while the session check runs at `/`, the front page must not appear and then swap to the dashboard. Covered in the Task 1 test with a held `/api/auth/me`.
2. **Signed-out deep links:** `/products` signed out must still redirect to `/login`, not to the front page. Only `/` changes. Task 1 test.
3. **Sign-out:** after Çıkış the user lands on `/login` (existing behaviour). Opening `/` afterwards shows the front page, with no stale dashboard. Task 1 test.
4. **Language choice before sign-up:** EN chosen on the front page carries over to `/register`, which reads `kobi_lang`. Task 1 test.
5. **Carousel under reduced motion and keyboard:** with `prefers-reduced-motion: reduce` the card never changes by itself. Tab focus pauses rotation. Hidden cards are not in the accessibility tree. Task 2 tests.

---

### Task 1: Route gate and landing shell

**Files:**
- Create: `frontend/src/components/HomeGate.tsx`
- Create: `frontend/src/pages/landing/Landing.tsx` (page shell: top bar, `<main id="main">`, hero text block, final call, footer)
- Create: `frontend/src/pages/landing/LandingTopBar.tsx`
- Modify: `frontend/src/App.tsx`. Move `/` out of the `Layout > ProtectedRoute` group:
  ```
  <Route path="/" element={<HomeGate />}>
    <Route element={<ProtectedRoute />}><Route index element={<Dashboard />} /></Route>
  </Route>
  ```
  This route sits beside, not inside, the existing `<Route element={<Layout />}>` group.
- Modify: `frontend/src/i18n/tr.json`, `en.json` (keys `landing.title`, `landing.nav.*`, `landing.hero.*`, `landing.final.*`, `landing.footer.*`)
- Test: `frontend/e2e/landing.spec.ts`

**Interfaces:**
- Consumes:
  - `useAuth()` → `{ user, loading }`.
  - `Layout` (renders `<Outlet/>`).
  - `LanguageSwitch` (`onDark` prop).
  - `Button` from `components/ui/Button`.
  - `helpers.ts` (`loginFast`, `resetDemo`).
- Produces:
  - `HomeGate(): JSX.Element`. It returns `<Landing/>` when `!loading && !user`, and `<Layout/>` otherwise. While loading, `Layout` shows no top bar and the outlet shows `ProtectedRoute`'s `role="status"` skeleton.
  - `Landing(): JSX.Element`. It sets `document.title` to `t('landing.title')` and keeps it in sync on language change.
  - Section slots that Tasks 2 and 3 fill. In page order:
    - the hero with a right-hand slot for `<SampleCarousel/>`;
    - then `<LandingSections/>`;
    - then the final call and the footer.
  - In this task `LandingSections` does not exist yet. Leave a single `{/* sections */}` placeholder where it goes, and leave the carousel slot empty.
  - Hero anchors used later:
    - The "Nasıl çalışır?" link targets `#helpers`. Task 3 creates the element with that id.
    - Both sign-up buttons are `<Link to="/register">`.

Copy for this task, verbatim (TR; write natural EN):
- `landing.nav.login`: "Giriş yap"
- `landing.nav.start`: "Ücretsiz başlayın"
- `landing.hero.title`: "Ürününüzü dünyaya satın. Hazırlığı biz yapalım."
- `landing.hero.body`: "Ürününüzü Türkçe anlatın. KOBİ-GPT İngilizce vitrininizi, gümrük kodu önerinizi ve alıcıya mektuplarınızı hazırlar." `landing.hero.bodyStrong` (bold): "Siz onaylamadan hiçbir şey gitmez."
- `landing.hero.regions`: ["Avrupa","Amerika","Orta Doğu","Asya","Afrika"] (render as chips)
- `landing.hero.cta`: "Ücretsiz hesap açın"
- `landing.hero.how`: "Nasıl çalışır?"
- `landing.hero.small`: "Kredi kartı gerekmez · Türkçe · Telefondan da çalışır"
- `landing.final.title`: "İlk ihracatınıza bugün başlayın"
- `landing.final.body`: "Hesap açmak birkaç dakika sürer. Ürününüzü anlatın, gerisini birlikte hazırlayalım."
- `landing.footer.privacy`: "Aydınlatma Metni"
- `landing.title`: "KOBİ-GPT — Ürününüzü dünyaya satın"

**Look:**
- **Top bar:** `bg-deep`, logo `KOB<span class="text-logo">İ</span>-GPT` in `font-serif`, `LanguageSwitch onDark`, the "Giriş yap" link (`on-teal`), and a copper "Ücretsiz başlayın" link styled as the primary button. All of it fits at 320 px.
- **Hero:** `bg-deep` with white `h1` in `font-serif`, and the body in `#CFE3E1`.
- **Final call:** `bg-deep`, centred.
- **Page:** on cream.

- [ ] **Step 1: Write the failing tests** in `e2e/landing.spec.ts`:

```ts
import { expect, test } from '@playwright/test'
import { loginFast, resetDemo } from './helpers'

test.beforeEach(async () => { await resetDemo() })

test('signed-out visitors at / see the front page and can start sign-up', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1, name: 'Ürününüzü dünyaya satın. Hazırlığı biz yapalım.' })).toBeVisible()
  expect(await page.locator('main').evaluate((el) => !!el.closest('.producer'))).toBe(true)
  await expect(page).toHaveTitle('KOBİ-GPT — Ürününüzü dünyaya satın')
  await page.getByRole('link', { name: 'Ücretsiz hesap açın' }).first().click()
  await expect(page).toHaveURL(/\/register$/)
  await page.goto('/')
  await page.getByRole('link', { name: 'Giriş yap' }).first().click() // top bar; the footer has one too
  await expect(page).toHaveURL(/\/login$/)
})

test('signed-in users at / get the dashboard and never see the front page', async ({ page }) => {
  await loginFast(page, 'bozkurt@demo.local')
  let release!: () => void
  const held = new Promise<void>((r) => { release = r })
  await page.route('**/api/auth/me', async (route) => { await held; await route.continue() })
  await page.goto('/')
  await expect(page.getByRole('status', { name: 'Yükleniyor…' })).toBeVisible()
  await expect(page.getByRole('heading', { level: 1, name: /dünyaya satın/ })).toHaveCount(0)
  release()
  await expect(page.getByRole('heading', { name: 'İhracat Panosu' })).toBeVisible()
  await expect(page.getByRole('heading', { level: 1, name: /dünyaya satın/ })).toHaveCount(0)
})

test('signed-out deep links still go to login', async ({ page }) => {
  await page.goto('/products')
  await expect(page).toHaveURL(/\/login$/)
})

test('after sign-out, / shows the front page again', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await loginFast(page, 'bozkurt@demo.local')
  await page.getByRole('navigation', { name: 'Ana menü' }).getByRole('button', { name: 'Çıkış' }).click()
  await expect(page).toHaveURL(/\/login$/)
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1, name: /dünyaya satın/ })).toBeVisible()
})

test('English chosen on the front page carries over to sign-up', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'EN' }).click()
  await expect(page.getByRole('heading', { level: 1 })).not.toHaveText(/dünyaya satın/)
  await page.getByRole('link', { name: /free account/i }).first().click()
  await expect(page).toHaveURL(/\/register$/)
  await expect(page.getByLabel('Email')).toBeVisible()
})

test('front page fits a 320 px phone', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  await page.goto('/')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})
```

Adjust only two things, to match existing labels: the selector of the sign-out button (read `SideNav.tsx` for its accessible name), and the English email label on `/register`. Keep each test's intent.

- [ ] **Step 2: Run** from `frontend/`: `PYTHON=C:/Users/MIKE/Documents/KOBI-GPT/backend/.venv/Scripts/python.exe npx playwright test e2e/landing.spec.ts`. Expected: the front-page tests FAIL (today `/` redirects to `/login`). The deep-link test passes already as a guard.
- [ ] **Step 3: Implement** `HomeGate`, the `App.tsx` route change, `LandingTopBar`, the `Landing` shell and the copy above.
- [ ] **Step 4: Run** the full suite: `PYTHON=… npx playwright test`, plus `npm run build` and `npm run lint`. Expected: all pass. `demo-smoke` and `redesign` stay green, because they log in and land on the dashboard at `/`.
- [ ] **Step 5: Commit** with message `feat(landing): public front page shell at / for signed-out visitors`. Use `git add` on only the files above.

### Task 2: Hero sample-storefront carousel

**Files:**
- Create: `frontend/src/pages/landing/SampleCarousel.tsx`
- Create: `frontend/src/pages/landing/samples.ts` (the four sample storefronts, as data)
- Modify: `frontend/src/pages/landing/Landing.tsx` (put `<SampleCarousel/>` in the hero slot; below the text on phones, beside it from `md`)
- Modify: `tr.json`, `en.json` (`landing.samples.*`, `landing.carousel.*`)
- Test: `frontend/e2e/landing.spec.ts`

**Interfaces:**
- Consumes: the Task 1 hero slot.
- Produces:
  - `export type Sample = { id: string; product: string; country: string; buyerLang: 'en' | 'de'; gradient: string }`
  - `export const SAMPLES: Sample[]`, exactly four entries in this order:
    1. `towels`, `US`, `en`
    2. `olive-oil`, `JP`, `en`
    3. `fasteners`, `DE`, `de`
    4. `furniture`, `AE`, `en`

**What each card shows:**
- the label `t('landing.carousel.label', { country })`, i.e. "ÖRNEK EKRAN · VİTRİN · {{country}}" / "SAMPLE SCREEN · STOREFRONT · {{country}}";
- the country name from `countryName(code, i18n.language)`;
- a storefront headline in the buyer's language, held in `landing.samples.<id>.headline`. These stay the same in both UI languages because they are storefront text:
  - towels: "Premium Turkish Cotton Towels"
  - olive oil: "Extra Virgin Olive Oil from Ayvalık"
  - fasteners: "Verbindungselemente aus Bursa"
  - furniture: "Handcrafted Solid-Wood Furniture"
- a CSS-gradient image block;
- two text bars;
- a copper "Request a quote" / "Angebot anfordern" pill, which is not a link.

Below the cards:
- a line listing all four pairs, `landing.samples.<id>.pair`, e.g. "Havlu → ABD";
- dot buttons with `aria-label` `t('landing.carousel.show', { n, total })` and `aria-pressed` on the current one.

**Behaviour:**
- **Auto-advance** every 6000 ms.
- **Pause** while the pointer is over the carousel or focus is inside it.
- **Reduced motion:** with `matchMedia('(prefers-reduced-motion: reduce)')` the timer never starts.
- **Hidden cards:** only the current card is rendered visible. The others are `hidden` (or not rendered), so screen readers and `getByText` see one card.
- **Container:** `role="group"`, `aria-roledescription="carousel"`, `aria-label` `t('landing.carousel.name')`.

- [ ] **Step 1: Write the failing tests** (append to `landing.spec.ts`):

```ts
test('carousel shows one labelled sample at a time and the dots switch it', async ({ page }) => {
  await page.goto('/')
  const car = page.getByRole('group', { name: /örnek vitrin/i })
  await expect(car.getByText(/ÖRNEK EKRAN · VİTRİN/)).toHaveCount(1)
  await expect(car.getByText('Premium Turkish Cotton Towels')).toBeVisible()
  await car.getByRole('button', { name: /3/ }).click()
  await expect(car.getByText('Verbindungselemente aus Bursa')).toBeVisible()
  await expect(car.getByText('Premium Turkish Cotton Towels')).toBeHidden()
})

test('carousel advances on its own, but not under reduced motion or while focused', async ({ page }) => {
  await page.clock.install()
  await page.goto('/')
  const car = page.getByRole('group', { name: /örnek vitrin/i })
  await page.clock.runFor(6500)
  await expect(car.getByText('Extra Virgin Olive Oil from Ayvalık')).toBeVisible()
  await car.getByRole('button', { name: /1/ }).focus()
  await page.clock.runFor(13000)
  await expect(car.getByText('Extra Virgin Olive Oil from Ayvalık')).toBeVisible()
})

test('carousel stays still under reduced motion', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.clock.install()
  await page.goto('/')
  await page.clock.runFor(20000)
  await expect(page.getByRole('group', { name: /örnek vitrin/i }).getByText('Premium Turkish Cotton Towels')).toBeVisible()
})
```

`landing.carousel.name` is "Örnek vitrinler" / "Sample storefronts", and `landing.carousel.show` is "{{n}}. örneği göster ({{total}} örnek)" / "Show sample {{n}} of {{total}}". The dot regexes above rely on the number appearing in the label. Keep each dot's number as its first digit.

- [ ] **Step 2: Run** `PYTHON=… npx playwright test e2e/landing.spec.ts -g carousel`. Expected: FAIL (no carousel yet).
- [ ] **Step 3: Implement** `samples.ts`, `SampleCarousel` and the hero placement.
- [ ] **Step 4: Run** the full suite, build and lint. Expected: all pass. No sideways scroll at 320 px (the Task 1 test).
- [ ] **Step 5: Commit** with message `feat(landing): rotating sample storefronts across products and markets`.

### Task 3: The sections — questions, helpers, languages and markets, tools, example week, trust

**Files:**
- Create: `frontend/src/pages/landing/LandingSections.tsx`. It renders the sections in this order: products band, questions, helpers, languages and markets, tools, example week, trust. Split it into small files in the same folder if it passes about 200 lines: `HelperSamples.tsx` for the three sample screens and `MarketsBand.tsx`.
- Modify: `frontend/src/pages/landing/Landing.tsx` (replace the placeholder with `<LandingSections/>`)
- Modify: `tr.json`, `en.json` (`landing.products.*`, `landing.questions.*`, `landing.helpers.*`, `landing.markets.*`, `landing.tools.*`, `landing.week.*`, `landing.trust.*`)
- Test: `frontend/e2e/landing.spec.ts`

**Interfaces:**
- Consumes:
  - `EXPORT_COUNTRIES` and `countryName(code, lang)` from `src/data/countries.ts`.
  - `Card` from `components/ui/Card`.
  - The `#helpers` anchor target that Task 1's "Nasıl çalışır?" link points to.
- Produces:
  - Section ids `helpers`, `helper-storefront`, `helper-gtip` and `helper-buyers`. The question cards link to them:
    - questions 1 → storefront
    - questions 2 → GTİP
    - questions 3 → buyers
    - questions 4 → GTİP

Copy and content, verbatim from the spec's sections 3–9. Each Turkish string below goes in exactly as written.

**Products band.** "Her ürün için:" followed by: Gıda · Tekstil ve havlu · Otomotiv yan sanayi · Mobilya · Seramik · Makine parçaları · Kozmetik · ve daha fazlası.

**Questions.**
- Heading `h2`: "Aklınızdaki dört soru".
- Sub: "İhracata başlayan her üretici bunları sorar. Her birinin cevabı uygulamada hazır."
- Four linked cards:
  - "Yabancı alıcı beni nasıl bulur?" / "Kendi dilinde bir vitrin"
  - "Gümrük kodum ne?" / "Gerekçeli GTİP önerisi"
  - "Alıcıya ne yazarım, nasıl fiyat veririm?" / "Onayınıza sunulan taslaklar"
  - "Devlet desteği var mı?" / "Size uyan destekler, kaynağıyla"

**Helpers.** Heading `h2` "Üç yardımcı, tek amaç: ilk ihracatınız" (id `helpers`), sub "Sırayla ilerler; her adımı siz kontrol edersiniz." Three numbered blocks; sides alternate from `md` and stack below.

1. "Dijital Vitrin"
   - Text: "Ürününüzü bir kez Türkçe anlatın; dünyanın her yerindeki alıcılar için İngilizce bir satış sayfası hazırlanır. Alıcılar oradan teklif ister."
   - Bullets: "İngilizce metin, sizin fotoğraflarınızla" · "Tek tıkla yayınlayın, istediğiniz zaman düzenleyin".
   - Sample: "ÖRNEK EKRAN · VİTRİN · Japonya", "Extra Virgin Olive Oil from Ayvalık".
2. "GTİP ve Destekler"
   - Text: "Ürününüzün gümrük kodu (GTİP) önerisi ve size uyan Türk devlet ihracat destekleri — her bilgi resmi kaynağıyla."
   - Bullets: "Gerekçe ve güven seviyesiyle" · "GTİP bir öneridir — gümrük müşavirinizle teyit edin".
   - Sample: "ÖRNEK EKRAN · GTİP ÖNERİSİ · GÜVEN: ORTA", "7318.15 — çelik cıvata", "Gerekçe: dişli, somunlu kullanım", "Müşavirinizle teyit edin".
3. "Alıcı Ajanı"
   - Text: "Alıcı adayları için alıcının dilinde mektup ve teklif taslakları hazırlanır; Türkçe çevirisiyle size gelir."
   - Bullets: "\"Onayla ve Gönder\" demeden hiçbir mesaj gitmez" · "Fiyat ve teslim şartlarını siz belirlersiniz".
   - Sample: "ÖRNEK EKRAN · ONAY BEKLİYOR · BAE", "Dear Mr. Al Mansoori, …", "TR: Sayın Al Mansoori, …", and a copper "Onayla ve Gönder" pill (not a button).

**Languages and markets.**
- Heading `h2` "Dünyaya açılan diller ve pazarlar".
- Sub: `t('landing.markets.sub', { count: EXPORT_COUNTRIES.length })` = "{{count}} ülkeyi hedef pazar olarak seçebilirsiniz. Vitrin dilleri büyüyor."
- **Storefront languages:** chips.
  - Filled: "English ✓" and "Deutsch ✓".
  - Dashed `border-field`, with `muted` text:
    - "Français · yakında"
    - "Español · yakında"
    - "العربية · yakında" (`lang="ar" dir="rtl"` on the name only)
    - "Русский · yakında" (`lang="ru"`)
  - "yakında" is i18n (`coming soon`); the language names are not translated.
- **Target markets:** six region rows. The countries are names from `countryName`, three or four per region, then "…".
  - Avrupa: DE, FR, NL, PL
  - Amerika: US, CA, MX, BR
  - Orta Doğu: AE, SA, QA
  - Asya: JP, KR, IN
  - Afrika: EG, MA, NG, ZA
  - Komşular: AZ, GE, KZ
  - Every code must be in `EXPORT_COUNTRIES`.

**Tools.** Heading `h2` "Yolda işinizi kolaylaştıranlar", sub "İhracat başladığında da yanınızda." Four tiles:
- "Teklif PDF'i" / "Incoterm, tahmini navlun, geçerlilik tarihiyle"
- "Satış süreci" / "Hangi alıcı hangi aşamada, tek bakışta"
- "Nakit planı" / "Alacak, borç ve TCMB kuruyla TL karşılığı"
- "Bildirimler" / "Yeni teklif isteği gelince haber verir"

**Example week.**
- Heading `h2` "Denizli'den bir havlu atölyesinin ilk haftası".
- Four steps:
  - "1. gün" / "Atölye ürününü anlatır; İngilizce vitrin hazır."
  - "2. gün" / "GTİP önerisi ve uygun devlet destekleri çıkar."
  - "5. gün" / "ABD ve Dubai'deki üç alıcıya mektup taslağı; sahibi ikisini onaylar."
  - "1. hafta" / "İlk teklif isteği vitrinden gelir."
- Caption: "Örnek senaryo — gerçek bir firma değildir. Süreler tahminidir."

**Trust.** Heading `h2` "Neden güvenebilirsiniz". Three tiles:
- "Son söz sizde" / "Yapay zekâ taslak hazırlar; gönderen, fiyat veren, imzalayan sizsiniz."
- "Uydurma kural yok" / "Mevzuat bilgisi yalnızca kontrol edilmiş kaynaklardan gelir, tarihiyle."
- "Verileriniz sizin" / "Verileriniz KVKK kapsamında korunur; taban fiyatınız alıcıya asla gösterilmez."

**Fonts.** Import `@fontsource/noto-sans/cyrillic-400.css` in `Landing.tsx` only, so "Русский" uses Noto Sans. No Arabic font: "العربية" uses the system font.

- [ ] **Step 1: Write the failing tests** (append):

```ts
test('the page answers the four questions and links each to its helper', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: /Gümrük kodum ne\?/ }).click()
  await expect(page.locator('#helper-gtip')).toBeInViewport()
  await expect(page.getByText('GTİP bir öneridir — gümrük müşavirinizle teyit edin')).toBeVisible()
  for (const h of ['Aklınızdaki dört soru', 'Üç yardımcı, tek amaç: ilk ihracatınız', 'Dünyaya açılan diller ve pazarlar', 'Yolda işinizi kolaylaştıranlar', 'Neden güvenebilirsiniz'])
    await expect(page.getByRole('heading', { level: 2, name: h })).toBeVisible()
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
})

test('languages: English and German available, four more marked as coming', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText(/42 ülkeyi hedef pazar olarak seçebilirsiniz/)).toBeVisible()
  for (const l of ['Français', 'Español', 'العربية', 'Русский']) await expect(page.getByText(new RegExp(`${l}.*yakında`))).toBeVisible()
  await expect(page.getByText(/English ✓/)).toBeVisible()
  await expect(page.getByText(/Deutsch ✓/)).toBeVisible()
})

test('every sample is labelled and the example week says it is an example', async ({ page }) => {
  await page.goto('/')
  expect(await page.getByText(/ÖRNEK EKRAN/).count()).toBeGreaterThanOrEqual(4) // 1 visible carousel card + 3 helper samples
  await expect(page.getByText('Örnek senaryo — gerçek bir firma değildir. Süreler tahminidir.')).toBeVisible()
})

test('English page has no Turkish copy left and no missing keys', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'EN' }).click()
  const text = await page.locator('body').innerText()
  for (const tr of ['Ücretsiz', 'Aklınızdaki', 'yakında', 'Örnek senaryo', 'Neden güvenebilirsiniz']) expect(text).not.toContain(tr)
  expect(text).not.toMatch(/landing\.\w+/) // no raw i18n keys
  await page.getByRole('button', { name: 'TR' }).click()
})

test('the landing copy exists in both languages', () => {
  const tr = JSON.parse(require('node:fs').readFileSync('src/i18n/tr.json', 'utf8')).landing
  const en = JSON.parse(require('node:fs').readFileSync('src/i18n/en.json', 'utf8')).landing
  const keys = (o: object, p = ''): string[] => Object.entries(o).flatMap(([k, v]) => (v && typeof v === 'object' && !Array.isArray(v) ? keys(v, `${p}${k}.`) : [`${p}${k}`]))
  expect(keys(en).sort()).toEqual(keys(tr).sort())
})
```

The repo's other spec reads files with `import { readFileSync } from 'node:fs'`. Use that import instead of `require` if `require` is not available in the spec's module mode.

- [ ] **Step 2: Run** `PYTHON=… npx playwright test e2e/landing.spec.ts`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the sections and copy.
- [ ] **Step 4: Run** the full suite, build and lint. Expected: all pass, including the 320 px no-sideways-scroll test.
- [ ] **Step 5: Commit** with message `feat(landing): questions, three helpers, languages and markets, tools, example week, trust`.

### Task 4: Look check and polish

**Files:**
- Modify: `frontend/e2e/screens.spec.ts`. In the signed-out group, add `/` at 375×812 and 1280×800, in TR and in EN. Save to `test-results/screens/landing-<lang>-<width>.png`.
- Modify: only `frontend/src/pages/landing/*`, and only where the screenshots show a problem.

**Interfaces:** consumes everything above.

- [ ] **Step 1: Run** `SCREENS=1 PYTHON=… npx playwright test e2e/screens.spec.ts`. Read every landing screenshot (both widths, both languages) with the Read tool. Check for:
  - clipped or overlapping text;
  - English lines that break badly;
  - a carousel card taller than the hero on phones;
  - sections that look unbalanced;
  - text on teal that isn't one of the allowed colours;
  - anything that reads as Germany- or pistachio-focused.
- [ ] **Step 2: Fix** each item with the smallest class or copy change. English copy may be reworded for natural flow. Turkish copy stays as the spec has it.
- [ ] **Step 3: Contrast.** Extend the existing contrast test in `e2e/redesign.spec.ts` with:
  - `#8FB3B0` on deep;
  - `muted` on `#F3EEE5` (the cream band background), if the markets band uses it.

  Each must be ≥ 4.5.
- [ ] **Step 4: Run** `PYTHON=… npx playwright test`, `SCREENS=1 PYTHON=… npx playwright test e2e/screens.spec.ts`, `npm run build` and `npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** with message `fix(landing): polish from the screenshot check`. In the report, list the 4 landing screenshot paths so the controller can show them to the owner.
