import { expect, test, type Page } from '@playwright/test'

// Seed test accounts: with DATABASE_URL=mongomock:// and SEED_PASSWORD empty the password is the documented demo default.
const PASS = process.env.SEED_PASSWORD || 'demo12345'

async function login(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(email)
  await page.getByLabel('Şifre').fill(PASS)
  await page.getByRole('button', { name: 'Giriş yap' }).click()
  await expect(page.getByRole('heading', { name: 'İhracat Panosu' })).toBeVisible()
}

test.beforeEach(async ({ request }) => {
  // Return Gaziantep to its clean seed state so reruns against a reused server start the same way.
  const r = await request.post('/api/auth/login', { data: { email: 'admin@kobi-gpt.local', password: PASS } })
  expect(r.ok()).toBeTruthy()
  expect((await request.post('/api/demo/reset/gaziantep')).ok()).toBeTruthy()
  // The language choice is saved on the account; the English test must not leak into the next run.
  expect((await request.post('/api/auth/login', { data: { email: 'bozkurt@demo.local', password: PASS } })).ok()).toBeTruthy()
  expect((await request.patch('/api/auth/me', { data: { ui_language: 'tr' } })).ok()).toBeTruthy()
})

test('demo path: login, generate storefront, leads, approvals', async ({ page }) => {
  await login(page, 'bozkurt@demo.local')

  await page.goto('/storefront')
  await page.getByRole('button', { name: 'Vitrini oluştur' }).click()
  await expect(page.getByText('Vitrininizi düzenleyin')).toBeVisible({ timeout: 45_000 })
  // German preview from the template fallback, never the Turkish product name
  await expect(page.getByText('Geröstete Pistazien in der Schale').first()).toBeVisible()

  await page.goto('/leads')
  await expect(page.getByRole('heading', { name: 'Alıcılar' })).toBeVisible()
  await expect(page.locator('tbody tr').first()).toBeVisible() // seeded demo leads are listed

  await page.goto('/approvals')
  await expect(page.locator('main')).not.toBeEmpty()
})

test('language switch to English', async ({ page }) => {
  await login(page, 'bozkurt@demo.local')
  await page.getByRole('button', { name: 'EN' }).click()
  await expect(page.getByRole('heading', { name: 'İhracat Panosu' })).toBeHidden()
})

test('unknown public storefront shows not-found, not a crash', async ({ page }) => {
  await page.goto('/s/does-not-exist')
  await expect(page.getByText(/does not exist|existiert nicht/)).toBeVisible()
})
