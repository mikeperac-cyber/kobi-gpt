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

test('producer pages use the teal browser bar, storefronts keep navy', async ({ page }) => {
  const color = () => page.locator('meta[name="theme-color"]').getAttribute('content')
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  expect(await color()).toBe('#0F3D3E')
  await page.goto('/s/does-not-exist')
  await page.waitForLoadState('networkidle')
  expect(await color()).toBe('#0B1F3A')
})
