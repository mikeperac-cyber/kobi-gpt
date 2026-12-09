import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { login, loginAs, loginFast, resetDemo } from './helpers'

// clean seed state, so the editor test always starts from the 'Vitrini oluştur' screen
test.beforeEach(async () => { await resetDemo() })

// custom-property values come back as written; the build may lowercase hex, so compare lowercased
const css = (sel: string, prop: string) => (page: import('@playwright/test').Page) =>
  page.locator(sel).first().evaluate((el, p) => getComputedStyle(el).getPropertyValue(p).trim().toLowerCase(), prop)

test('producer app is cream with serif headings', async ({ page }) => {
  await login(page, 'bozkurt@demo.local')
  expect(await css('.producer', 'background-color')(page)).toBe('rgb(251, 248, 243)')
  expect(await css('main h1, main h2', 'font-family')(page)).toContain('noto serif')
  expect(await css('.producer', '--color-slate-600')(page)).toBe('#55706f')
})

test('buyer storefront pages keep the stock look', async ({ page }) => {
  await page.goto('/s/does-not-exist')
  await expect(page.getByText(/does not exist|existiert nicht/)).toBeVisible()
  expect(await page.locator('.producer').count()).toBe(0)
  const root = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--color-slate-600').trim())
  const body = await page.evaluate(() => getComputedStyle(document.body).getPropertyValue('--color-slate-600').trim())
  expect(body).toBe(root)
  expect(await page.evaluate(() => getComputedStyle(document.body).getPropertyValue('--font-serif').toLowerCase())).not.toContain('noto serif')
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
  // the preview keeps the buyer font and text colour, not the producer serif / ink
  const look = await page.locator('.buyer-look').first().evaluate((el) => {
    const h = el.querySelector('h1, h2, h3')
    return { color: getComputedStyle(el).color, heading: h ? getComputedStyle(h).fontFamily.toLowerCase() : null }
  })
  expect(look.color).toBe('rgb(11, 31, 58)')
  expect(look.heading).not.toBeNull()
  expect(look.heading).not.toContain('noto serif')
})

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

test('side menu groups the pages and marks the current one', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await loginFast(page, 'bozkurt@demo.local')
  const nav = page.getByRole('navigation', { name: 'Ana menü' })
  for (const name of ['Ana sayfa', 'Firmam', 'Ürünler', 'Uyum ve GTİP', 'Vitrin', 'Alıcılar', 'Onaylar', 'Satış süreci', 'Nakit planı'])
    await expect(nav.getByRole('link', { name: new RegExp(`^${name}`) })).toBeVisible()
  for (const g of ['Hazırlık', 'Satış', 'Para']) await expect(nav.getByText(g, { exact: true })).toBeVisible()
  await nav.getByRole('link', { name: /^Ürünler/ }).click()
  await expect(nav.getByRole('link', { name: /^Ürünler/ })).toHaveAttribute('aria-current', 'page')
  // the active link is white, the others the pale teal (both colour classes are on the active link)
  await expect(nav.getByRole('link', { name: /^Ürünler/ })).toHaveCSS('color', 'rgb(255, 255, 255)')
  await expect(nav.getByRole('link', { name: /^Firmam/ })).toHaveCSS('color', 'rgb(207, 227, 225)')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})

test('menu links show a light focus outline on teal', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await loginFast(page, 'bozkurt@demo.local')
  const link = page.getByRole('navigation', { name: 'Ana menü' }).getByRole('link', { name: /^Firmam/ })
  await link.focus()
  expect(await link.evaluate((el) => getComputedStyle(el).outlineColor)).toBe('rgb(255, 255, 255)')
})

test('approvals counter follows a draft and its rejection without navigating', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await loginFast(page, 'bozkurt@demo.local')
  const link = page.getByRole('navigation', { name: 'Ana menü' }).getByRole('link', { name: /^Onaylar/ })
  await expect(link).toHaveText('Onaylar') // the reset seed has nothing waiting
  // a draft made through the API (template fallback, no LLM key); reject, never approve: nothing may leave the machine
  const leads = await (await page.request.get('/api/leads')).json()
  expect((await page.request.post(`/api/leads/${leads[0].id}/draft`, { data: { tone: [] } })).ok()).toBeTruthy()
  await page.goto('/approvals')
  await expect(link).toContainText('1')
  await expect(link.getByLabel('1 bekliyor')).toBeVisible()
  await page.getByRole('button', { name: 'Reddet' }).click()
  await page.getByLabel('Neden reddediyorsunuz?').fill('test')
  await page.getByRole('dialog').getByRole('button', { name: 'Reddet' }).click()
  await expect(page.getByText('Onay bekleyen bir şey yok.')).toBeVisible()
  await expect(link).toHaveText('Onaylar') // same page, no navigation
})

test('sign-in and setup screens have no side menu; admin reaches admin links', async ({ page }) => {
  await page.goto('/login')
  await expect(page.getByRole('navigation', { name: 'Ana menü' })).toHaveCount(0)
  await loginAs(page, 'admin@kobi-gpt.local') // the admin account has no company, so it lands on setup
  await expect(page.getByRole('navigation', { name: 'Ana menü' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Yönetim' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Hesabım' })).toBeVisible()
})

test('long English labels fit the side menu', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await loginFast(page, 'bozkurt@demo.local')
  await page.getByRole('button', { name: 'EN' }).click()
  const nav = page.getByRole('navigation', { name: 'Main menu' })
  await expect(nav.getByRole('link', { name: /^Compliance & HS code/ })).toBeVisible()
  expect(await nav.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true)
  await page.getByRole('button', { name: 'TR' }).click() // the language is saved on the account
})

test('skip link is visible and not covered by the side menu when focused', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await loginFast(page, 'bozkurt@demo.local')
  const skip = page.getByRole('link', { name: 'İçeriğe geç' })
  await skip.focus()
  await expect(skip).toBeVisible()
  const top = await skip.evaluate((el) => {
    const r = el.getBoundingClientRect()
    return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) === el
  })
  expect(top).toBe(true)
})

test('sign-out button stays inside the viewport at 1280x720, also for admins', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 })
  await loginFast(page, 'bozkurt@demo.local')
  const out = page.locator('aside').getByRole('button', { name: 'Çıkış' })
  const fits = () => out.evaluate((el) => { const r = el.getBoundingClientRect(); return r.top >= 0 && r.bottom <= window.innerHeight })
  expect(await fits()).toBe(true)
  // an admin with a company has four more rows in the footer (the seeded admin has no company, so fake the flag)
  await page.route('**/api/auth/me', async (route) => {
    const res = await route.fetch()
    await route.fulfill({ response: res, json: { ...(await res.json()), is_admin: true } })
  })
  await page.reload()
  await expect(page.locator('aside').getByRole('link', { name: 'Yönetim' })).toBeVisible()
  expect(await fits()).toBe(true)
})

test('phone: bottom bar with five slots and a working Daha sheet', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await loginFast(page, 'bozkurt@demo.local')
  const bar = page.getByRole('navigation', { name: 'Ana menü' })
  for (const n of ['Ana sayfa', 'Ürünler', 'Alıcılar', 'Onaylar']) await expect(bar.getByRole('link', { name: new RegExp(`^${n}`) })).toBeVisible()
  await expect(bar.getByRole('link', { name: /^Ana sayfa/ })).toHaveAttribute('aria-current', 'page')
  await bar.getByRole('button', { name: 'Daha' }).click()
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByRole('link', { name: /^Nakit planı/ })).toBeVisible()
  await expect(sheet.getByRole('link', { name: 'Hesabım' })).toBeVisible()
  await expect(sheet.getByRole('button', { name: 'Çıkış' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(sheet).toHaveCount(0)
  await expect(bar.getByRole('button', { name: 'Daha' })).toBeFocused()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})

test('phone: choosing a link in the sheet closes it and opens the page', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await loginFast(page, 'bozkurt@demo.local')
  await page.getByRole('button', { name: 'Menüyü aç' }).click()
  await expect(page.getByRole('dialog').getByRole('button', { name: 'Kapat' })).toBeFocused()
  await page.getByRole('dialog').getByRole('link', { name: /^Nakit planı/ }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page).toHaveURL(/\/cash/)
})

test('phone: last content is not hidden behind the bottom bar', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await loginFast(page, 'bozkurt@demo.local')
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  const barTop = await page.getByRole('navigation', { name: 'Ana menü' }).evaluate((el) => el.getBoundingClientRect().top)
  const footerBottom = await page.getByRole('link', { name: 'Aydınlatma Metni' }).evaluate((el) => el.getBoundingClientRect().bottom)
  expect(footerBottom).toBeLessThanOrEqual(barTop)
})

test('phone: English bottom bar fits at 375 px', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await loginFast(page, 'bozkurt@demo.local')
  await page.getByRole('button', { name: 'Menüyü aç' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'EN' }).click()
  await page.keyboard.press('Escape')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.getByRole('button', { name: 'Open menu' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'TR' }).click()
})

test('desktop: no bottom bar and one main menu', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await loginFast(page, 'bozkurt@demo.local')
  await expect(page.getByRole('navigation', { name: 'Ana menü' })).toHaveCount(1)
  await expect(page.getByRole('button', { name: 'Daha' })).toBeHidden()
})

test('phone: the page behind the open sheet is inert and does not scroll', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await loginFast(page, 'bozkurt@demo.local')
  const state = () => page.evaluate(() => ({
    inert: !!document.querySelector('main')?.closest('[inert]'),
    barInert: !!document.querySelector('nav[aria-label="Ana menü"]')?.closest('[inert]'),
    overflow: getComputedStyle(document.body).overflow,
  }))
  expect(await state()).toEqual({ inert: false, barInert: false, overflow: 'visible' })
  await page.getByRole('button', { name: 'Menüyü aç' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  expect(await state()).toEqual({ inert: true, barInert: true, overflow: 'hidden' })
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  expect(await state()).toEqual({ inert: false, barInert: false, overflow: 'visible' })
  await expect(page.getByRole('button', { name: 'Menüyü aç' })).toBeFocused()
})

test('phone: widening the screen closes the sheet and frees the page', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await loginFast(page, 'bozkurt@demo.local')
  await page.getByRole('navigation', { name: 'Ana menü' }).getByRole('button', { name: 'Daha' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.setViewportSize({ width: 1024, height: 768 })
  await expect(page.getByRole('dialog')).toHaveCount(0)
  expect(await page.evaluate(() => document.querySelectorAll('[inert]').length)).toBe(0)
  expect(await page.evaluate(() => getComputedStyle(document.body).overflow)).not.toBe('hidden')
  await page.getByRole('navigation', { name: 'Ana menü' }).getByRole('link', { name: /^Firmam/ }).click()
  await expect(page).toHaveURL(/\/company/)
})

// WCAG 2.x contrast, computed from the token values in index.css so a palette change that breaks reading fails here.
const lum = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const ratio = (a: string, b: string) => { const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x); return (hi + 0.05) / (lo + 0.05) }
const cssText = readFileSync('src/index.css', 'utf8')
const tok = (name: string) => {
  const m = cssText.match(new RegExp(`--color-${name}: *(#[0-9a-fA-F]{6})`))
  if (!m) throw new Error(`token ${name} not found in index.css`)
  return m[1]
}

test('trade-house colour pairs meet WCAG contrast', () => {
  const white = '#FFFFFF'
  for (const bg of [tok('cream'), white])
    for (const fg of ['ink', 'muted', 'slate-500', 'accent', 'danger'])
      expect(ratio(tok(fg), bg), `${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5)
  expect(ratio(tok('field'), white), 'input border on white').toBeGreaterThanOrEqual(3)
  expect(ratio(white, tok('accent')), 'white on accent').toBeGreaterThanOrEqual(4.5)
  expect(ratio(white, tok('accent-hover')), 'white on accent-hover').toBeGreaterThanOrEqual(4.5)
  // front page: markets band background, question-card marker
  expect(ratio(tok('muted'), '#F3EEE5'), 'muted on markets band').toBeGreaterThanOrEqual(4.5)
  expect(ratio(tok('accent'), white), 'accent on white').toBeGreaterThanOrEqual(4.5)
  // side-menu text colours are literals in components/frame
  for (const fg of ['#CFE3E1', '#8FB3B0']) expect(ratio(fg, tok('deep')), `${fg} on deep`).toBeGreaterThanOrEqual(4.5)
})

test('while the session check runs, the page shows a loading state, not a blank screen', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await loginFast(page, 'bozkurt@demo.local')
  let release!: () => void
  const held = new Promise<void>((r) => { release = r })
  await page.route('**/api/auth/me', async (route) => { await held; await route.continue() })
  await page.reload()
  await expect(page.getByRole('status', { name: 'Yükleniyor…' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Aydınlatma Metni' })).toBeVisible()
  await expect(page.getByRole('navigation', { name: 'Ana menü' })).toHaveCount(0) // no menu until we know which frame
  release()
  await expect(page.getByRole('navigation', { name: 'Ana menü' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'İhracat Panosu' })).toBeVisible()
})
