import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { loginFast, resetDemo } from './helpers'

test.beforeEach(async () => { await resetDemo() })

test('signed-out visitors at / see the front page and can start sign-up', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1, name: 'Ürününüzü dünyaya satın. Hazırlığı biz yapalım.' })).toBeVisible()
  expect(await page.locator('main').evaluate((el) => !!el.closest('.producer'))).toBe(true)
  await expect(page).toHaveTitle('KOBİ-GPT | Ürününüzü dünyaya satın')
  await page.getByRole('link', { name: 'Ücretsiz hesap açın' }).first().click()
  await expect(page).toHaveURL(/\/register$/)
  await page.goto('/')
  await page.getByRole('link', { name: 'Giriş yap' }).first().click() // top bar; the footer has one too
  await expect(page).toHaveURL(/\/login$/)
  await expect(page).not.toHaveTitle('KOBİ-GPT | Ürününüzü dünyaya satın')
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

test('signed-out visitors see the front page at once, while the session check is still running', async ({ page }) => {
  let release!: () => void
  const held = new Promise<void>((r) => { release = r })
  await page.route('**/api/auth/me', async (route) => { await held; await route.continue() })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1, name: /dünyaya satın/ })).toBeVisible()
  release()
})

test('signed-out deep links still go to login', async ({ page }) => {
  await page.goto('/products')
  await expect(page).toHaveURL(/\/login$/)
})

test('after sign-out, / shows the front page again', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await loginFast(page, 'bozkurt@demo.local')
  await page.getByRole('button', { name: 'Çıkış' }).click()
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

test('carousel shows one labelled sample at a time and the product tabs switch it', async ({ page }) => {
  await page.goto('/')
  const car = page.getByRole('group', { name: /örnek vitrin/i })
  await expect(car.getByText(/ÖRNEK EKRAN · VİTRİN/)).toHaveCount(1)
  await expect(car.getByText('Premium Turkish Cotton Towels')).toBeVisible()
  await expect(car.getByText('Woven in Denizli from 100% Turkish cotton, in hotel and retail grades.')).toBeVisible()
  await expect(car.getByRole('button', { name: 'Havlu → ABD' })).toHaveAttribute('aria-pressed', 'true')
  await car.getByRole('button', { name: 'Bağlantı elemanı → Almanya' }).click()
  await expect(car.getByText('Verbindungselemente aus Bursa')).toBeVisible()
  await expect(car.getByText('Mindestmenge 50.000 Stk. · Lieferung in 5 Wochen')).toBeVisible()
  await expect(car.getByText('Premium Turkish Cotton Towels')).toBeHidden()
})

test('the regions are a sentence, not buttons that do nothing', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText("Avrupa, Amerika, Orta Doğu, Asya ve Afrika'daki alıcılara ulaşın.")).toBeVisible()
  await expect(page.locator('section').first().locator('li', { hasText: 'Avrupa' })).toHaveCount(0)
})

test('carousel advances on its own, but not under reduced motion or while focused', async ({ page }) => {
  await page.clock.install()
  await page.goto('/')
  const car = page.getByRole('group', { name: /örnek vitrin/i })
  await expect(car.getByText('Premium Turkish Cotton Towels')).toBeVisible() // lazy page mounted, timer armed
  await page.clock.runFor(6500)
  await expect(car.getByText('Extra Virgin Olive Oil from Ayvalık')).toBeVisible()
  await car.getByRole('button', { name: 'Havlu → ABD' }).focus()
  await page.clock.runFor(13000)
  await expect(car.getByText('Extra Virgin Olive Oil from Ayvalık')).toBeVisible()
})

test('carousel stays still under reduced motion', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.clock.install()
  await page.goto('/')
  const group = page.getByRole('group', { name: /örnek vitrin/i })
  const towels = group.getByText('Premium Turkish Cotton Towels')
  await expect(towels).toBeVisible() // lazy page mounted
  await expect(group.getByRole('button', { name: 'Durdur' })).toHaveCount(0) // nothing rotates, so no pause control
  await page.clock.runFor(7000) // one tick (6000) is enough; a full cycle would wrap back to towels
  await expect(towels).toBeVisible()
})

test('the page answers the four questions and links each to its helper', async ({ page }) => {
  await page.goto('/')
  const targets: [RegExp, string][] = [[/Yabancı alıcı beni nasıl bulur\?/, '#helper-storefront'], [/Gümrük kodum ne\?/, '#helper-gtip'], [/Alıcıya ne yazarım/, '#helper-buyers'], [/Devlet desteği var mı\?/, '#helper-gtip']]
  for (const [name, href] of targets) await expect(page.getByRole('link', { name })).toHaveAttribute('href', href)
  await page.getByRole('link', { name: /Gümrük kodum ne\?/ }).click()
  await expect(page.locator('#helper-gtip')).toBeInViewport()
  await expect(page.getByText('GTİP bir öneridir. Gümrük müşavirinizle teyit edin.')).toBeVisible()
  for (const h of ['İhracata başlarken akla gelen dört soru', 'İlk ihracatınız için üç yardımcı', 'Vitrin dilleri ve hedef pazarlar', 'Satış başladığında işinize yarayacak araçlar', 'Neden güvenebilirsiniz'])
    await expect(page.getByRole('heading', { level: 2, name: h })).toBeVisible()
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
})

test('languages: English and German available, four more marked as coming', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText(/42 ülkeyi hedef pazar olarak seçebilirsiniz/)).toBeVisible()
  for (const l of ['Français', 'Español', 'العربية', 'Русский']) await expect(page.getByText(new RegExp(`${l}.*yakında`))).toBeVisible()
  await expect(page.getByText(/English ✓/)).toBeVisible()
  await expect(page.getByText(/Deutsch ✓/)).toBeVisible()
  await expect(page.locator('[lang="ar"][dir="rtl"]')).toHaveText('العربية')
  await expect(page.locator('[lang="ru"]')).toHaveText('Русский')
  for (const l of ['English ✓', 'Deutsch ✓']) await expect(page.getByText(l, { exact: true })).toHaveClass(/bg-deep/)
  for (const l of ['Français', 'Español', 'العربية', 'Русский']) await expect(page.locator('li').filter({ hasText: new RegExp(l + '.*yakında') })).not.toHaveClass(/bg-deep/)
})

test('every sample is labelled and the example week says it is an example', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('Örnek senaryodur, gerçek bir firma değildir. Süreler tahminidir.')).toBeVisible()
  await expect(page.getByText("ABD ve Dubai'deki üç alıcı adayına tanıtım e-postası hazırlanır. Firma sahibi ikisini onaylayıp gönderir.")).toBeVisible()
  expect(await page.getByText(/ÖRNEK EKRAN/).count()).toBeGreaterThanOrEqual(4) // 1 visible carousel card + 3 helper samples
})

test('English page has no Turkish copy left and no missing keys', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 2, name: 'Neden güvenebilirsiniz' })).toBeVisible()
  await page.getByRole('button', { name: 'EN' }).click()
  const text = await page.locator('body').innerText()
  for (const tr of ['Ücretsiz', 'akla gelen', 'yakında', 'Örnek senaryo', 'Neden güvenebilirsiniz']) expect(text).not.toContain(tr)
  expect(text).not.toMatch(/landing\.\w+/) // no raw i18n keys
  await page.getByRole('button', { name: 'TR' }).click()
})

test('the landing copy exists in both languages', () => {
  const tr = JSON.parse(readFileSync('src/i18n/tr.json', 'utf8')).landing
  const en = JSON.parse(readFileSync('src/i18n/en.json', 'utf8')).landing
  const keys = (o: object, p = ''): string[] => Object.entries(o).flatMap(([k, v]) => (v && typeof v === 'object' && !Array.isArray(v) ? keys(v, `${p}${k}.`) : [`${p}${k}`]))
  expect(keys(en).sort()).toEqual(keys(tr).sort())
})

test('carousel can be stopped and started with a button', async ({ page }) => {
  const leave = async () => {
    await page.mouse.move(0, 0) // leave hover
    await page.evaluate(() => (document.activeElement as HTMLElement)?.blur()) // leave focus
  }
  await page.clock.install()
  await page.goto('/')
  const car = page.getByRole('group', { name: /örnek vitrin/i })
  await expect(car.getByText('Premium Turkish Cotton Towels')).toBeVisible()
  await car.getByRole('button', { name: 'Durdur' }).click()
  await leave()
  await page.clock.runFor(7000)
  await expect(car.getByText('Premium Turkish Cotton Towels')).toBeVisible()
  await car.getByRole('button', { name: 'Oynat' }).click()
  await leave()
  await page.clock.runFor(7000)
  await expect(car.getByText('Extra Virgin Olive Oil from Ayvalık')).toBeVisible()
})

test('the pause button is named by its word only', async ({ page }) => {
  await page.goto('/')
  const car = page.getByRole('group', { name: /örnek vitrin/i })
  await expect(car.getByRole('button', { name: 'Durdur', exact: true })).toBeVisible()
  await car.getByRole('button', { name: 'Durdur', exact: true }).click()
  await expect(car.getByRole('button', { name: 'Oynat', exact: true })).toBeVisible()
})
