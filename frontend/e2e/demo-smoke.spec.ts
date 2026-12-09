import { expect, test } from '@playwright/test'
import { login, resetDemo } from './helpers'

test.beforeEach(async () => { await resetDemo() })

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
