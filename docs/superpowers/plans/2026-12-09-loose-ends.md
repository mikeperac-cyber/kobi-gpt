# Loose Ends Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close three small gaps left by the redesign and the front page:
- users without a company can open Hesabım;
- the front page's pause button reads cleanly to screen readers;
- the browser bar colour matches the trade-house look in the producer app without touching buyer storefronts.

**Architecture:** Three independent one-file fixes in the frontend, each with one browser test.

**Tech Stack:** React 19, react-router 7, react-i18next, Playwright e2e.

**Spec:** No separate design doc. This is item 6 of the owner's priority list (2026-12-09), and the open decisions recorded in `docs/superpowers/specs/2026-12-09-ui-redesign-design.md` (Hesabım without a company; `theme-color`). iPhone safe-area is dropped (see the last section of this plan).

## Global Constraints

- Buyer storefronts (`/s/...`, rendered by `PublicApp`) must look and behave exactly as before, including the `theme-color` meta tag.
- Every text exists in Turkish and English. No new dependency.
- Commits carry no attribution lines. Do not push.
- Run tests from `frontend/`: `PYTHON=C:/Users/MIKE/Documents/KOBI-GPT/backend/.venv/Scripts/python.exe npx playwright test <file>`.

## Review Focus

1. **A user without a company opening Hesabım** sees the account page (download data, delete account), not the setup wizard. Every other signed-in page still sends them to setup. Covered in the Task 1 test.
2. **Leaving the producer app for a storefront in the same tab** (for example from the storefront preview link) must give the storefront its original navy `theme-color`. Covered in the Task 3 test.

---

### Task 1: Hesabım works before setup

**Files:**
- Modify: `frontend/src/components/ProtectedRoute.tsx`. Line 12's redirect condition also lets `pathname === '/account'` through.
- Test: `frontend/e2e/loose-ends.spec.ts` (create)

**Interfaces:** none new.

- [ ] **Step 1: Write the failing test**

```ts
import { expect, test } from '@playwright/test'
import { PASS } from './helpers'

test('a new user without a company can open Hesabım, other pages still go to setup', async ({ page }) => {
  await page.goto('/register')
  await page.getByLabel('Ad soyad').fill('Deneme Üretici')
  await page.getByLabel('E-posta').fill(`nocompany-${Date.now()}@test.local`)
  await page.getByLabel('Şifre').fill(PASS)
  await page.getByRole('checkbox').check()
  await page.getByRole('button', { name: 'Hesap oluştur' }).click()
  await expect(page).toHaveURL(/\/onboarding$/)
  await page.getByRole('link', { name: 'Hesabım' }).click()
  await expect(page).toHaveURL(/\/account$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Hesabım' })).toBeVisible()
  await page.goto('/products')
  await expect(page).toHaveURL(/\/onboarding$/)
})
```

Adjust only the field labels and the submit button name to match `Register.tsx` and `tr.json` (`auth.name` "Ad soyad", `auth.registerTitle` "Hesap oluştur"). Keep the intent.

- [ ] **Step 2: Run it.** Expected: FAIL, because the URL stays `/onboarding` after the click.
- [ ] **Step 3: Implement** the one-condition change in `ProtectedRoute.tsx`.
- [ ] **Step 4: Run** the test, then the full suite, `npm run build` and `npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** with message `fix(account): Hesabım opens before company setup`.

### Task 2: The pause button reads cleanly

**Files:**
- Modify: `frontend/src/pages/landing/SampleCarousel.tsx:60`. Put the `▶` / `❚❚` glyphs in `<span aria-hidden="true">`, so the accessible name is only "Durdur" / "Oynat" (EN "Pause" / "Play").
- Test: `frontend/e2e/landing.spec.ts` (append)

- [ ] **Step 1: Write the failing test**

```ts
test('the pause button is named by its word only', async ({ page }) => {
  await page.goto('/')
  const car = page.getByRole('group', { name: /örnek vitrin/i })
  await expect(car.getByRole('button', { name: 'Durdur', exact: true })).toBeVisible()
  await car.getByRole('button', { name: 'Durdur', exact: true }).click()
  await expect(car.getByRole('button', { name: 'Oynat', exact: true })).toBeVisible()
})
```

- [ ] **Step 2: Run it.** Expected: FAIL, because the name today is "❚❚ Durdur".
- [ ] **Step 3: Implement** the span.
- [ ] **Step 4: Run** `e2e/landing.spec.ts` in full, plus build and lint. Expected: all pass.
- [ ] **Step 5: Commit** with message `fix(landing): pause button name without the symbols`.

### Task 3: Teal browser bar in the producer app only

**Files:**
- Modify: `frontend/src/ProducerApp.tsx`. On mount, set `meta[name="theme-color"]` content to `#0F3D3E` (token `deep`). On unmount, restore the previous value.
- Do not modify `frontend/index.html` (navy `#0B1F3A` stays the default for storefronts).
- Test: `frontend/e2e/loose-ends.spec.ts` (append)

**Interfaces:** none new. Read `frontend/src/main.tsx` / `ProducerRoot.tsx` to confirm how the producer and public roots are chosen. If a storefront is reached by full page load, the restore never runs; that is fine, because the page reloads with the `index.html` value.

- [ ] **Step 1: Write the failing test**

```ts
test('producer pages use the teal browser bar, storefronts keep navy', async ({ page }) => {
  const color = () => page.locator('meta[name="theme-color"]').getAttribute('content')
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  expect(await color()).toBe('#0F3D3E')
  await page.goto('/s/does-not-exist')
  await page.waitForLoadState('networkidle')
  expect(await color()).toBe('#0B1F3A')
})
```

- [ ] **Step 2: Run it.** Expected: FAIL on the first `color()` (`#0B1F3A`).
- [ ] **Step 3: Implement** the effect in `ProducerApp.tsx`.
- [ ] **Step 4: Run** `e2e/loose-ends.spec.ts`, the full suite, build and lint. Expected: all pass.
- [ ] **Step 5: Commit** with message `fix(ui): teal browser bar in the producer app`.

## Dropped: iPhone safe-area

The bottom bar, the menu sheet and the page padding already add `env(safe-area-inset-bottom)`. `index.html` does not set `viewport-fit=cover`, so iOS keeps every page inside the safe area itself, and those paddings are simply zero. Turning on edge-to-edge (`viewport-fit=cover`) would also need left and right insets on the side menu in landscape, plus a real-iPhone check. It buys only looks, so it is not part of this plan.
