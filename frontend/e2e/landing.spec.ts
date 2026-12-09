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
