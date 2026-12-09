import { expect, test } from '@playwright/test'
import { PASS, login } from './helpers'

test.beforeEach(async ({ request }) => {
  // clean seed state, so the editor test always starts from the 'Vitrini oluştur' screen
  expect((await request.post('/api/auth/login', { data: { email: 'admin@kobi-gpt.local', password: PASS } })).ok()).toBeTruthy()
  expect((await request.post('/api/demo/reset/gaziantep')).ok()).toBeTruthy()
})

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
