import { expect, type Page } from '@playwright/test'

// Seed test accounts: with DATABASE_URL=mongomock:// and SEED_PASSWORD empty the password is the documented demo default.
export const PASS = process.env.SEED_PASSWORD || 'demo12345'

export async function login(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('E-posta').fill(email)
  await page.getByLabel('Şifre').fill(PASS)
  await page.getByRole('button', { name: 'Giriş yap' }).click()
  await expect(page.getByRole('heading', { name: 'İhracat Panosu' })).toBeVisible()
}
