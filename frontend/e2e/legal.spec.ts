import { expect, test } from '@playwright/test'

test('terms and refund policy are reachable before signing up', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('contentinfo').getByRole('link', { name: 'Kullanım Koşulları ve İade' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Kullanım Koşulları' })).toBeVisible()
  await expect(page.getByRole('heading', { level: 1, name: 'İade Politikası' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '5. Krediler ve planlar' })).toBeVisible()
  await page.goto('/register')
  await expect(page.getByRole('link', { name: 'Kullanım Koşulları' })).toHaveAttribute('href', '/terms')
  await expect(page.getByRole('link', { name: 'İade Politikası' })).toHaveAttribute('href', '/terms#iade')
  await page.goto('/privacy')
  await expect(page.getByRole('heading', { name: 'Yurt dışına aktarım ve hizmet sağlayıcılar' })).toBeVisible()
})
