# Redesign Step 1: Trade-House Look Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every producer screen gets the approved "trade house" look (deep teal, cream, serif headings, copper actions) and a new grouped app frame, while buyer storefronts stay exactly as they are.

**Architecture:** Tailwind v4 theme tokens carry the new palette. A `.producer` class on the producer app's root re-points the existing `navy` and `slate-*` CSS variables to warm values, so the ~300 raw colour classes in pages change without being edited. Storefront code never sits under `.producer`, and the storefront preview inside the editor opts back out with `.buyer-look`. The shared `components/ui/*` parts get the new styles. `Layout.tsx` is rebuilt into a side menu (≥ md), a phone top bar and bottom bar, and a bare frame for signed-out and onboarding screens.

**Tech Stack:** React 19, Vite 8, Tailwind CSS v4 (`@theme` in `src/index.css`), react-i18next, react-router 7, Playwright e2e (`frontend/e2e`), oxlint, `tsc -b`.

**Spec:** `docs/superpowers/specs/2026-12-09-ui-redesign-design.md`. Read it; the "Calls made after the builder check" section is binding.

## Global Constraints

- No behaviour changes: same fields, same API calls (except the one counter read in Task 3), no copy rewrites beyond the new `menu.*` keys.
- Buyer storefront (`/s/...`, `src/storefront/*`, `themes.ts`) and the editor's storefront preview must render exactly as before.
- Palette (exact): deep `#0F3D3E`, cream `#FBF8F3`, ink `#1F2A2A`, muted `#55706F`, accent `#B45309`, accent-hover `#92400E`, line `#E6DFD3`, field border `#857B6C`, success `#0F7A4A`, logo accent `#E8A25C`. Errors stay the existing red `brand` (`#C8102E`).
- Fonts are self-hosted only (`@fontsource`); never load from Google. Headings use Noto Serif 600 with latin + latin-ext subsets.
- Every producer label in Turkish (default) and English.
- Keep: `min-h-11` touch targets, visible focus outlines, skip link, `<nav aria-label>`, `aria-current` on the active link.
- Text contrast ≥ 4.5:1 and input borders ≥ 3:1 (WCAG AA). The values above are pre-checked; any value you add must be checked too.
- No new runtime dependency except `@fontsource/noto-serif`. No icon library: inline SVG.
- Commits: no attribution lines. Do not push.
- Ruling (spec deviation, not observable): the spec says error uses of `brand` move to a `danger` token. Instead `brand` stays red inside `.producer`, so the 65 existing `text-brand` error messages stay red without being renamed. `danger` is added as the same red for new code (the Button `danger` variant). Cost if wrong: one later rename pass.

## Review Focus

1. **Focus outline on the teal menu:** the global focus outline is navy, which is invisible on deep teal. Menu links need a light outline (Task 3 test).
2. **Long names in a narrow menu:** a long company name ("Bozkurt Antep Fıstığı") or English labels ("Compliance & HS code") must wrap or truncate in the side menu, and fit the 5-slot bottom bar at 375 px without sideways scroll (Task 3 and 4 tests).
3. **Bottom bar covering content:** the last item on a page and the Modal must not hide behind the fixed bottom bar. The page needs bottom padding, the Modal sits above the bar, and the bar respects the iPhone safe area (Task 4 test).
4. **Admin without a company:** today admins see admin links in the header even before setup. In the bare frame they must still reach Hesabım and the admin pages (Task 3 test).
5. **Storefront leak:** any remap placed on `:root`/`body` instead of `.producer` silently restyles buyers' storefronts (Task 1 test).

---

### Task 1: Theme foundation (tokens, producer scope, serif headings, storefront insulation)

**Files:**
- Modify: `frontend/src/index.css`
- Modify: `frontend/src/ProducerApp.tsx` (wrap the tree in `<div className="producer min-h-screen">`; import the serif font files)
- Modify: `frontend/src/pages/storefront/Editor.tsx:95` (wrap `<StorefrontView …/>` in `<div className="buyer-look">`)
- Modify: `frontend/package.json` (add `@fontsource/noto-serif`)
- Create: `frontend/e2e/helpers.ts` (move `PASS` and `login(page, email)` out of `demo-smoke.spec.ts`; that spec imports them)
- Test: `frontend/e2e/redesign.spec.ts`

**Interfaces:**
- Produces Tailwind tokens (used as `bg-cream`, `text-ink`, `bg-accent`, …) for all later tasks: `--color-deep`, `--color-cream`, `--color-ink`, `--color-muted`, `--color-accent`, `--color-accent-hover`, `--color-line`, `--color-field`, `--color-success`, `--color-danger` (= `#C8102E`, same as `brand`), `--color-logo` (`#E8A25C`), `--font-serif: "Noto Serif", Georgia, serif`.
- Produces CSS classes: `.producer` (warm overrides + `background: var(--color-cream); color: var(--color-ink)`), `.buyer-look` (restores stock values).
- Produces `e2e/helpers.ts`: `export const PASS: string`, `export async function login(page: Page, email: string): Promise<void>` (unchanged behaviour).

Inside `.producer`, re-point these variables (exact values):

| Variable | Value |
|---|---|
| `--color-navy` | `#0F3D3E` |
| `--color-slate-50` | `#FBF8F3` |
| `--color-slate-100` | `#F3EEE5` |
| `--color-slate-200` | `#E6DFD3` |
| `--color-slate-300` | `#CFC6B6` |
| `--color-slate-400` | `#A89F90` |
| `--color-slate-500` | `#62706F` |
| `--color-slate-600` | `#55706F` |
| `--color-slate-700` | `#3A4F4E` |
| `--color-slate-800` | `#2A3B3B` |
| `--color-slate-900` | `#1F2A2A` |

`.buyer-look` restores stock values. On `:root`, declare `--stock-navy: var(--color-navy)` and `--stock-slate-50 … --stock-slate-900` the same way. Each resolves at `:root` to the stock value and inherits that value. `.buyer-look` then sets `--color-navy: var(--stock-navy)` and each `--color-slate-N: var(--stock-slate-N)`. Also `.buyer-look h1, .buyer-look h2, .buyer-look h3 { font-family: inherit }` from the storefront's own font, so the serif rule below does not leak into the preview. `.producer :is(h1,h2,h3) { font-family: var(--font-serif) }`, except inside `.buyer-look`.

Tailwind v4 emits only theme variables that are used somewhere (verified in the Tailwind docs; `@theme static` forces all of them). The stock aliases therefore exist only for slate steps the app uses, and that is enough because those are the only ones the storefront can use. Do not switch the whole theme to `static`.

Leave the `body { @apply bg-slate-50 text-navy font-sans; }` rule as it is: `body` sits above `.producer`, so it keeps stock values for storefront pages.

- [ ] **Step 1: Write the failing tests** in `e2e/redesign.spec.ts`

```ts
import { expect, test } from '@playwright/test'
import { login } from './helpers'

// custom-property values come back as written; the build may lowercase hex, so compare lowercased
const css = (sel: string, prop: string) => (page: import('@playwright/test').Page) =>
  page.locator(sel).first().evaluate((el, p) => getComputedStyle(el).getPropertyValue(p).trim().toLowerCase(), prop)

test('producer app is cream with serif headings', async ({ page }) => {
  await login(page, 'bozkurt@demo.local')
  expect(await css('.producer', 'background-color')(page)).toBe('rgb(251, 248, 243)')
  expect(await css('main h1, main h2', 'font-family')(page)).toContain('Noto Serif')
  expect(await css('.producer', '--color-slate-600')(page)).toBe('#55706f')
})

test('buyer storefront pages keep the stock look', async ({ page }) => {
  await page.goto('/s/does-not-exist')
  await expect(page.getByText(/does not exist|existiert nicht/)).toBeVisible()
  expect(await page.locator('.producer').count()).toBe(0)
  const root = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--color-slate-600').trim())
  const body = await page.evaluate(() => getComputedStyle(document.body).getPropertyValue('--color-slate-600').trim())
  expect(body).toBe(root)
  expect(await page.evaluate(() => getComputedStyle(document.body).getPropertyValue('--color-navy').trim().toLowerCase())).toBe('#0b1f3a')
})

test('storefront preview in the editor keeps the buyer look', async ({ page }) => {
  await login(page, 'bozkurt@demo.local')
  await page.goto('/storefront')
  await page.getByRole('button', { name: 'Vitrini oluştur' }).click()
  await expect(page.getByText('Vitrininizi düzenleyin')).toBeVisible({ timeout: 45_000 })
  const v = await page.locator('.buyer-look').first().evaluate((el) => {
    const s = getComputedStyle(el); return [s.getPropertyValue('--color-navy').trim().toLowerCase(), s.getPropertyValue('--color-slate-600').trim()]
  })
  const root = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--color-slate-600').trim())
  expect(v).toEqual(['#0b1f3a', root])
})
```

- [ ] **Step 2: Run to verify they fail.** Run from `frontend/`: `npx playwright test e2e/redesign.spec.ts`. Expected: the first and third tests FAIL (`.producer` not found). The second test passes already; it is the guard.
- [ ] **Step 3: Implement.** Follow the Files list and the variable table. `npm i @fontsource/noto-serif`, and import `@fontsource/noto-serif/latin-600.css` and `latin-ext-600.css` in `ProducerApp.tsx`. Move `login`/`PASS` into `e2e/helpers.ts` and import them in `demo-smoke.spec.ts`.
- [ ] **Step 4: Run** `npx playwright test` (both spec files). Expected: all PASS. Also `npm run build` and `npm run lint`: no errors.
- [ ] **Step 5: Commit** `git add frontend/src/index.css frontend/src/ProducerApp.tsx frontend/src/pages/storefront/Editor.tsx frontend/package.json frontend/package-lock.json frontend/e2e` with message `feat(ui): trade-house theme tokens scoped to the producer app; storefront insulated`.

### Task 2: Shared UI parts restyled

**Files:**
- Modify: `frontend/src/components/ui/Button.tsx`, `Card.tsx`, `Input.tsx`, `Select.tsx`, `Textarea.tsx`, `Badge.tsx`, `Modal.tsx`
- Modify (copper instead of red for actions, not errors): `pages/compliance/ReportPage.tsx:58`, `pages/dashboard/ModuleCard.tsx:13`, `pages/pipeline/Pipeline.tsx:45`, `pages/onboarding/Wizard.tsx:67` (progress bar), `pages/dashboard/Notifications.tsx:18` (unread dot). In each, `bg-brand` becomes `bg-accent`, and `hover:bg-red-800` becomes `hover:bg-accent-hover` where present.
- Test: `frontend/e2e/redesign.spec.ts`

**Interfaces:**
- Consumes: Task 1 tokens.
- Produces: `Button` variants `'primary' | 'secondary' | 'ghost' | 'danger'` (adds `danger`; the default stays `primary`). Existing call sites compile unchanged.

Styles (exact intent):
- `primary`: `bg-accent text-white hover:bg-accent-hover`.
- `secondary`: `bg-white text-deep border border-deep/30 hover:bg-cream`.
- `ghost`: `text-deep hover:bg-deep/5`.
- `danger`: `bg-danger text-white hover:bg-red-800`.
- Radius `rounded-lg`.
- Card: `bg-white rounded-xl shadow-[0_1px_3px_rgba(15,61,62,.12)] p-5` with no grey border.
- Input, Select, Textarea: `border-field rounded-lg bg-white`, focus outline `deep`.
- Select: `appearance-none` with a right-aligned inline-SVG chevron (data-URI background, ink colour) and right padding so text never runs under it.
- Modal: overlay `bg-ink/60`, panel `rounded-xl`, title in serif via the Task 1 heading rule.

Look for buttons that delete or reject (`grep -rn "variant=\"primary\"\|<Button" src/pages | grep -i "sil\|reddet\|delete\|reject"`). If one is styled as the main action, switch it to `variant="danger"`. If none, change nothing.

- [ ] **Step 1: Write the failing test**

```ts
test('shared parts use the trade-house styles', async ({ page }) => {
  await page.goto('/login')
  const btn = page.getByRole('button', { name: 'Giriş yap' })
  expect(await btn.evaluate((el) => getComputedStyle(el).backgroundColor)).toBe('rgb(180, 83, 9)')
  const input = page.getByLabel('E-posta')
  expect(await input.evaluate((el) => getComputedStyle(el).borderTopColor)).toBe('rgb(133, 123, 108)')
  await login(page, 'bozkurt@demo.local')
  await page.goto('/company')
  const sel = page.locator('main select').first()
  expect(await sel.evaluate((el) => getComputedStyle(el).appearance)).toBe('none')
})
```

- [ ] **Step 2: Run** `npx playwright test e2e/redesign.spec.ts -g "shared parts"`. Expected: FAIL (button is `rgb(200, 16, 46)`).
- [ ] **Step 3: Implement** the styles and the five `bg-brand` swaps above.
- [ ] **Step 4: Run** `npx playwright test`, `npm run build`, `npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** with message `feat(ui): copper buttons, softer cards, styled inputs and selects`.

### Task 3: App frame — side menu, top bar, bare frame, counters

**Files:**
- Modify: `frontend/src/components/Layout.tsx` (becomes the frame switch)
- Create: `frontend/src/components/frame/SideNav.tsx`, `frontend/src/components/frame/TopBar.tsx`, `frontend/src/components/frame/menu.ts`, `frontend/src/components/frame/useMenuCounts.ts`
- Modify: `frontend/src/i18n/tr.json`, `frontend/src/i18n/en.json` (new `menu` object)
- Modify: `frontend/src/pages/dashboard/Dashboard.tsx` (one small link to `/command-center`)
- Test: `frontend/e2e/redesign.spec.ts`

**Interfaces:**
- Consumes: Task 1 tokens, Task 2 Button.
- Produces (Task 4 uses these):
  - `menu.ts`: `export type MenuItem = { to: string; key: string; count?: 'leads' | 'approvals' }` and `export const MENU: { group: string | null; items: MenuItem[] }[]`. Exact groups, in order:
    1. `null` → `/` `menu.home`
    2. `menu.groupPrep` → `/company` `menu.company`, `/products` `menu.products`, `/compliance` `menu.compliance`
    3. `menu.groupSales` → `/storefront` `menu.storefront`, `/leads` `menu.leads` (count `leads`), `/approvals` `menu.approvals` (count `approvals`), `/pipeline` `menu.pipeline`
    4. `menu.groupMoney` → `/cash` `menu.cash`
  - `export const ADMIN_LINKS: [to: string, key: string][]`: the four existing `/admin/*` routes with their existing `nav.*` keys.
  - `useMenuCounts.ts`: `export function useMenuCounts(enabled: boolean): { leads: number; approvals: number }`.
    - `leads` = number of undismissed RFQ alerts from `useRfqAlerts` (pass the alerts in, or have Layout pass `alerts.length`; one source of truth, so Layout keeps the single `useRfqAlerts` call).
    - `approvals` = `leads.pending_approvals` from `api('/api/dashboard')`, read on mount, on route change and on `useOnRfq`. On error it stays at the last value; at start it is 0.
    - A count of 0 renders no badge.
  - `SideNav` and `TopBar` take `{ onOpenMenu?: () => void }` where needed. Task 4 adds `BottomBar` and the sheet.

Frame rules:
- **Full frame** when `user?.has_company`: SideNav fixed on the left at `md` and up (`w-60`, `bg-deep`).
  - Logo: `KOB<span class="text-logo">İ</span>-GPT` in serif white.
  - Group labels: small caps, `#8FB3B0`.
  - Links: `#CFE3E1`; the active link is white, semibold, `bg-white/10`, `aria-current="page"`.
  - Badges: `bg-accent text-white` pill with an `aria-label` from `menu.newCount`.
  - Footer: company name (truncate with `title` for the full name), `Hesabım`, admin links when `is_admin`, `LanguageSwitch`, Çıkış.
  - Focus outline inside the menu: `outline-white`.
  - Main content sits right of the menu, on cream.
- **Bare frame** when signed out or `!has_company`: TopBar only (teal, logo, `LanguageSwitch`; when signed in also Hesabım, admin links if `is_admin`, Çıkış) over cream. Content is centred, as today.
- Keep the skip link, the focus-on-route-change effect, `RfqToast`, and the privacy footer link.
- Below `md` in the full frame the side menu is hidden; TopBar shows logo and a ☰ button (`aria-label` `menu.openMenu`) that calls `onOpenMenu`. In this task the ☰ button may be inert; Task 4 wires it.
- `Dashboard.tsx`: under the page heading, a text link to `/command-center` with `menu.commandCenterLink`.

New i18n keys (exact):

| key | tr | en |
|---|---|---|
| `menu.home` | Ana sayfa | Home |
| `menu.groupPrep` | Hazırlık | Preparation |
| `menu.groupSales` | Satış | Sales |
| `menu.groupMoney` | Para | Money |
| `menu.company` | Firmam | My company |
| `menu.products` | Ürünler | Products |
| `menu.compliance` | Uyum ve GTİP | Compliance & HS code |
| `menu.storefront` | Vitrin | Storefront |
| `menu.leads` | Alıcılar | Buyers |
| `menu.approvals` | Onaylar | Approvals |
| `menu.pipeline` | Satış süreci | Sales pipeline |
| `menu.cash` | Nakit planı | Cash plan |
| `menu.more` | Daha | More |
| `menu.openMenu` | Menüyü aç | Open menu |
| `menu.close` | Kapat | Close |
| `menu.newCount` | {{count}} yeni | {{count}} new |
| `menu.commandCenterLink` | Komuta Merkezi'ne git | Go to Command Center |

- [ ] **Step 1: Write the failing tests**

```ts
test('side menu groups the pages and marks the current one', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await login(page, 'bozkurt@demo.local')
  const nav = page.getByRole('navigation', { name: 'Ana menü' })
  for (const name of ['Ana sayfa', 'Firmam', 'Ürünler', 'Uyum ve GTİP', 'Vitrin', 'Alıcılar', 'Onaylar', 'Satış süreci', 'Nakit planı'])
    await expect(nav.getByRole('link', { name: new RegExp(`^${name}`) })).toBeVisible()
  for (const g of ['Hazırlık', 'Satış', 'Para']) await expect(nav.getByText(g, { exact: true })).toBeVisible()
  await nav.getByRole('link', { name: /^Ürünler/ }).click()
  await expect(nav.getByRole('link', { name: /^Ürünler/ })).toHaveAttribute('aria-current', 'page')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})

test('menu links show a light focus outline on teal', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await login(page, 'bozkurt@demo.local')
  const link = page.getByRole('navigation', { name: 'Ana menü' }).getByRole('link', { name: /^Firmam/ })
  await link.focus()
  expect(await link.evaluate((el) => getComputedStyle(el).outlineColor)).toBe('rgb(255, 255, 255)')
})

test('approvals counter matches the server count', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await login(page, 'bozkurt@demo.local')
  const n = (await (await page.request.get('/api/dashboard')).json()).leads.pending_approvals
  const link = page.getByRole('navigation', { name: 'Ana menü' }).getByRole('link', { name: /^Onaylar/ })
  if (n > 0) await expect(link).toContainText(String(n)); else await expect(link).toHaveText('Onaylar')
})

test('sign-in and setup screens have no side menu; admin reaches admin links', async ({ page }) => {
  await page.goto('/login')
  await expect(page.getByRole('navigation', { name: 'Ana menü' })).toHaveCount(0)
  await login(page, 'admin@kobi-gpt.local')  // admin account; see note below
  await expect(page.getByRole('link', { name: 'Yönetim' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Hesabım' })).toBeVisible()
})

test('long English labels fit the side menu', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await login(page, 'bozkurt@demo.local')
  await page.getByRole('button', { name: 'EN' }).click()
  const nav = page.getByRole('navigation', { name: 'Main menu' })
  await expect(nav.getByRole('link', { name: /^Compliance & HS code/ })).toBeVisible()
  expect(await nav.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true)
  await page.getByRole('button', { name: 'TR' }).click()  // the language is saved on the account
})
```

Note on the admin test: `login()` waits for the heading "İhracat Panosu". If the admin account has no company and lands elsewhere, add a `loginAs(page, email, expectUrl?)` variant in `e2e/helpers.ts` that waits for navigation away from `/login` instead. Do not change what `login()` checks for the demo user.

- [ ] **Step 2: Run** `npx playwright test e2e/redesign.spec.ts`. Expected: the five new tests FAIL (no `Ana sayfa` link, old top bar).
- [ ] **Step 3: Implement** the frame per the rules and the i18n table.
- [ ] **Step 4: Run** `npx playwright test`, `npm run build`, `npm run lint`. Expected: all pass. `demo-smoke` must still pass unchanged apart from its import.
- [ ] **Step 5: Commit** with message `feat(ui): grouped teal side menu, bare frame for sign-in and setup, real menu counters`.

### Task 4: Phone frame — bottom bar and "Daha" sheet

**Files:**
- Create: `frontend/src/components/frame/BottomBar.tsx`, `frontend/src/components/frame/MenuSheet.tsx`
- Modify: `frontend/src/components/Layout.tsx`, `frontend/src/components/frame/TopBar.tsx` (wire ☰), `frontend/src/components/ui/Modal.tsx` (z-index above the bar if needed)
- Test: `frontend/e2e/redesign.spec.ts`

**Interfaces:**
- Consumes: `MENU`, `ADMIN_LINKS`, `useMenuCounts` from Task 3.
- Produces: `BottomBar({ counts, onMore })` and `MenuSheet({ open, onClose, counts })`.

Rules:
- Bottom bar, below `md`, full frame only. Fixed to the bottom, white with a `line` top border. Five slots: Ana sayfa `/`, Ürünler `/products`, Alıcılar `/leads` (badge), Onaylar `/approvals` (badge), Daha (button).
  - Each slot has an inline-SVG icon over its label, a ≥ 44 px target, and `aria-current` when active.
  - Padding-bottom is `env(safe-area-inset-bottom)`.
  - `main` gets bottom padding equal to the bar height below `md`.
- Daha and ☰ both open `MenuSheet`: a `role="dialog"` `aria-modal` panel from the bottom on cream. It lists every `MENU` group and item, plus the account area (Hesabım, admin links if admin, language, Çıkış).
  - Focus moves into the sheet when it opens and returns to the opener on close.
  - Escape and the close button (`menu.close`) close it; choosing a link closes it.
- The bar uses `z-40`; Modal stays `z-50`.

- [ ] **Step 1: Write the failing tests**

```ts
test('phone: bottom bar with five slots and a working Daha sheet', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await login(page, 'bozkurt@demo.local')
  const bar = page.getByRole('navigation', { name: 'Ana menü' })
  for (const n of ['Ana sayfa', 'Ürünler', 'Alıcılar', 'Onaylar']) await expect(bar.getByRole('link', { name: new RegExp(`^${n}`) })).toBeVisible()
  await bar.getByRole('button', { name: 'Daha' }).click()
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByRole('link', { name: /^Nakit planı/ })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(sheet).toHaveCount(0)
  await expect(bar.getByRole('button', { name: 'Daha' })).toBeFocused()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})

test('phone: last content is not hidden behind the bottom bar', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await login(page, 'bozkurt@demo.local')
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  const barTop = await page.getByRole('navigation', { name: 'Ana menü' }).evaluate((el) => el.getBoundingClientRect().top)
  const footerBottom = await page.getByRole('link', { name: 'Aydınlatma Metni' }).evaluate((el) => el.getBoundingClientRect().bottom)
  expect(footerBottom).toBeLessThanOrEqual(barTop)
})

test('phone: English bottom bar fits at 375 px', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await login(page, 'bozkurt@demo.local')
  await page.getByRole('button', { name: 'Menüyü aç' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'EN' }).click()
  await page.keyboard.press('Escape')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.getByRole('button', { name: 'Open menu' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'TR' }).click()
})
```

The phone bar is the main menu landmark below `md`, so it carries `aria-label` `nav.main`. The side menu is `display:none` there, so the name is not duplicated in the accessibility tree.

- [ ] **Step 2: Run** `npx playwright test e2e/redesign.spec.ts -g "phone"`. Expected: FAIL.
- [ ] **Step 3: Implement** per the rules.
- [ ] **Step 4: Run** `npx playwright test`, `npm run build`, `npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** with message `feat(ui): phone bottom bar and full menu sheet`.

### Task 5: Page sweep and acceptance check

**Files:**
- Modify: only pages where a raw class looks wrong in the new look. Expected examples: hard-coded `bg-white` page headers that should sit on cream, `underline decoration-brand` active styles, red used as a non-error accent. Do not touch layout, copy or behaviour.
- Create: `frontend/e2e/screens.spec.ts` (screenshot sweep, run on demand)

**Interfaces:** Consumes everything above.

- [ ] **Step 1: Write the sweep.**
  - For each route at 375×812 and 1280×800, as `bozkurt@demo.local`: `/`, `/command-center`, `/cash`, `/company`, `/products`, `/storefront`, `/compliance`, `/leads`, `/approvals`, `/pipeline`, `/account`.
  - As admin: `/admin/kb`, `/admin/stats`, `/admin/verifications`, `/admin/logistics-rates`.
  - Signed out: `/login`, `/register`, `/privacy`, `/s/does-not-exist`.
  - Assert no horizontal scroll and save a full-page screenshot to `test-results/screens/<route>-<width>.png`.
  - Skip the file unless `SCREENS=1` is set, so the normal run stays fast.
- [ ] **Step 2: Run** `SCREENS=1 npx playwright test e2e/screens.spec.ts`. Look at every screenshot. List what looks wrong: grey-blue leftovers, red non-error accents, white bars on cream, clipped text.
- [ ] **Step 3: Fix** each item with the smallest class change.
- [ ] **Step 4: Contrast check.** Assert the pairs below with a small script or a test that computes WCAG ratios:
  - ink, muted, `slate-500`, accent and danger on cream and on white: ≥ 4.5;
  - field on white: ≥ 3;
  - white on accent: ≥ 4.5;
  - `#CFE3E1` and `#8FB3B0` on deep: ≥ 4.5.
- [ ] **Step 5: Run** `npx playwright test`, `SCREENS=1 npx playwright test e2e/screens.spec.ts`, `npm run build`, `npm run lint`. Expected: all pass, and the screenshots show the trade-house look everywhere. `/s/does-not-exist` must look as before.
- [ ] **Step 6: Commit** with message `fix(ui): page leftovers in the trade-house look`.
