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
  await expect(page).not.toHaveTitle('KOBİ-GPT — Ürününüzü dünyaya satın')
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
  await expect(car.getByText('Premium Turkish Cotton Towels')).toBeVisible() // lazy page mounted, timer armed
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
  const towels = page.getByRole('group', { name: /örnek vitrin/i }).getByText('Premium Turkish Cotton Towels')
  await expect(towels).toBeVisible() // lazy page mounted
  await page.clock.runFor(7000) // one tick (6000) is enough; a full cycle would wrap back to towels
  await expect(towels).toBeVisible()
})
